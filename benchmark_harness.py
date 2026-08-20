import time
import os
import csv
import random
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from db_clients import BoltDbClient, FalkorDbClient, ArangoDbClient
from dotenv import load_dotenv

# Load connection settings
load_dotenv()

RESULTS_DIR = "results"
os.makedirs(RESULTS_DIR, exist_ok=True)

# Selection of databases
def get_configured_clients():
    clients = []

    # 1. CognoDB Cloud
    cognoDB_uri = os.getenv("COGNODB_URI")
    if cognoDB_uri:
        clients.append(BoltDbClient(
            "CognoDB",
            cognoDB_uri,
            os.getenv("COGNODB_USER", "cognodb"),
            os.getenv("COGNODB_PASSWORD", "")
        ))

    # 2. Neo4j Local/Cloud
    neo4j_uri = os.getenv("NEO4J_URI")
    if neo4j_uri:
        clients.append(BoltDbClient(
            "Neo4j",
            neo4j_uri,
            os.getenv("NEO4J_USER", "neo4j"),
            os.getenv("NEO4J_PASSWORD", "password")
        ))

    # 3. Memgraph Local/Cloud
    memgraph_uri = os.getenv("MEMGRAPH_URI")
    if memgraph_uri:
        clients.append(BoltDbClient(
            "Memgraph",
            memgraph_uri,
            os.getenv("MEMGRAPH_USER", ""),
            os.getenv("MEMGRAPH_PASSWORD", "")
        ))

    # 4. FalkorDB Local/Cloud
    falkordb_host = os.getenv("FALKORDB_HOST")
    if falkordb_host:
        clients.append(FalkorDbClient(
            "FalkorDB",
            falkordb_host,
            os.getenv("FALKORDB_PORT", "6379"),
            os.getenv("FALKORDB_PASSWORD", "")
        ))

    # 5. ArangoDB Local/Cloud
    arangodb_url = os.getenv("ARANGODB_URL")
    if arangodb_url:
        clients.append(ArangoDbClient(
            "ArangoDB",
            arangodb_url,
            os.getenv("ARANGODB_USER", "root"),
            os.getenv("ARANGODB_PASSWORD", ""),
            os.getenv("ARANGODB_DB", "_system")
        ))

    return clients

def load_dataset_from_csv():
    nodes = []
    edges = []
    
    # Read nodes
    with open("data/nodes.csv", "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader) # skip header
        for row in reader:
            nodes.append(row[0])
            
    # Read edges
    with open("data/edges.csv", "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader) # skip header
        for row in reader:
            edges.append((row[0], row[1]))
            
    return nodes, edges

def calculate_percentiles(latencies):
    if not latencies:
        return 0.0, 0.0
    sorted_lats = sorted(latencies)
    p50 = sorted_lats[int(len(sorted_lats) * 0.50)]
    p95 = sorted_lats[int(len(sorted_lats) * 0.95)]
    return p50 * 1000.0, p95 * 1000.0 # Convert to milliseconds

def run_concurrent_worker(client, duration, nodes, results_container):
    """
    Worker thread for the mixed read/write throughput benchmark.
    Performs 90% reads (traversal/lookup) and 10% writes (adding edges).
    """
    start_time = time.time()
    queries_run = 0
    failures = 0
    
    while time.time() - start_time < duration:
        try:
            op = random.random()
            if op < 0.90:
                # Read operation: 1-hop traversal (50%) or lookup (50%)
                node_id = random.choice(nodes)
                if random.random() < 0.5:
                    client.run_point_lookup_indexed(node_id)
                else:
                    client.run_traversal(node_id, 1)
            else:
                # Write operation: Link two random nodes
                from_id = random.choice(nodes)
                to_id = random.choice(nodes)
                client.run_write_test(from_id, to_id)
            queries_run += 1
        except Exception:
            failures += 1
            
    results_container["queries_run"] += queries_run
    results_container["failures"] += failures

def benchmark_client(client, nodes, edges):
    print(f"\n========================================")
    print(f"Starting Benchmark for: {client.name}")
    print(f"========================================")
    
    results = {}
    
    # 1. Connect
    try:
        client.connect()
        print(f"[{client.name}] Connected successfully.")
    except Exception as e:
        print(f"[{client.name}] Connection failed: {e}. Skipping database.")
        return None

    try:
        # 2. Clear Database
        print(f"[{client.name}] Wiping database clean...")
        client.clear_db()
        print(f"[{client.name}] Wiped successfully.")
        
        # 3. Setup Schema / Constraints
        print(f"[{client.name}] Creating indexes/constraints...")
        client.setup_schema()
        
        # 4. Ingest Benchmark (in batches of 1000)
        print(f"[{client.name}] Ingesting {len(nodes)} nodes & {len(edges)} edges...")
        batch_size = 1000
        
        # Node Ingestion
        start_time = time.time()
        for i in range(0, len(nodes), batch_size):
            batch = nodes[i : i + batch_size]
            client.ingest_nodes_batch(batch)
        node_ingest_time = time.time() - start_time
        node_throughput = len(nodes) / node_ingest_time
        print(f"[{client.name}] Node Ingestion: {node_throughput:.2f} nodes/sec (Time: {node_ingest_time:.2f}s)")
        
        # Edge Ingestion
        start_time = time.time()
        for i in range(0, len(edges), batch_size):
            batch = edges[i : i + batch_size]
            client.ingest_edges_batch(batch)
        edge_ingest_time = time.time() - start_time
        edge_throughput = len(edges) / edge_ingest_time
        print(f"[{client.name}] Edge Ingestion: {edge_throughput:.2f} relations/sec (Time: {edge_ingest_time:.2f}s)")
        
        total_ingest_time = node_ingest_time + edge_ingest_time
        results["ingest"] = {
            "node_throughput_sec": node_throughput,
            "edge_throughput_sec": edge_throughput,
            "total_load_time_sec": total_ingest_time
        }
        
        # Give DB a second to update indexes
        time.sleep(1)

        # 5. Warm up (Run traversals & lookups)
        print(f"[{client.name}] Warming up database caches...")
        warmup_nodes = random.sample(nodes, min(len(nodes), 200))
        for n in warmup_nodes:
            try:
                client.run_point_lookup_indexed(n)
                client.run_traversal(n, 1)
            except Exception:
                pass
        print(f"[{client.name}] Warm-up complete.")

        # 6. Read Workload: Point Lookups (Indexed vs Unindexed)
        print(f"[{client.name}] Running Point Lookups (100 iterations)...")
        test_nodes = random.sample(nodes, min(len(nodes), 100))
        
        # Indexed Lookups
        indexed_latencies = []
        for n in test_nodes:
            t0 = time.time()
            try:
                client.run_point_lookup_indexed(n)
                indexed_latencies.append(time.time() - t0)
            except Exception as e:
                print(f"[{client.name}] Indexed lookup failed for node {n}: {e}")
        
        p50_idx, p95_idx = calculate_percentiles(indexed_latencies)
        print(f"[{client.name}] Indexed Lookup: p50={p50_idx:.2f}ms, p95={p95_idx:.2f}ms")
        
        # Unindexed Lookups
        unindexed_latencies = []
        for n in test_nodes:
            t0 = time.time()
            try:
                client.run_point_lookup_unindexed(n)
                unindexed_latencies.append(time.time() - t0)
            except Exception as e:
                print(f"[{client.name}] Unindexed lookup failed for node {n}: {e}")
                
        p50_unidx, p95_unidx = calculate_percentiles(unindexed_latencies)
        print(f"[{client.name}] Unindexed Lookup: p50={p50_unidx:.2f}ms, p95={p95_unidx:.2f}ms")
        
        results["lookups"] = {
            "indexed_p50_ms": p50_idx,
            "indexed_p95_ms": p95_idx,
            "unindexed_p50_ms": p50_unidx,
            "unindexed_p95_ms": p95_unidx
        }

        # 7. Read Workload: Traversals (1-hop, 2-hop, 3-hop)
        print(f"[{client.name}] Running Traversals (100 iterations per depth)...")
        traversal_results = {}
        for depth in [1, 2, 3]:
            latencies = []
            # Run query 100 times on different random nodes
            for n in test_nodes:
                t0 = time.time()
                try:
                    client.run_traversal(n, depth)
                    latencies.append(time.time() - t0)
                except Exception as e:
                    # In 3-hop, some DB configurations might timeout, log and track it
                    pass
            p50_trav, p95_trav = calculate_percentiles(latencies)
            print(f"[{client.name}] {depth}-Hop Traversal: p50={p50_trav:.2f}ms, p95={p95_trav:.2f}ms (Completed: {len(latencies)}/100)")
            traversal_results[f"hop_{depth}"] = {
                "p50_ms": p50_trav,
                "p95_ms": p95_trav,
                "successful_runs": len(latencies)
            }
        results["traversals"] = traversal_results

        # 8. Aggregations (Group-by query)
        print(f"[{client.name}] Running Aggregations (100 iterations)...")
        agg_latencies = []
        for _ in range(100):
            t0 = time.time()
            try:
                client.run_aggregation()
                agg_latencies.append(time.time() - t0)
            except Exception as e:
                print(f"[{client.name}] Aggregation failed: {e}")
        p50_agg, p95_agg = calculate_percentiles(agg_latencies)
        print(f"[{client.name}] Aggregation (Group-by): p50={p50_agg:.2f}ms, p95={p95_agg:.2f}ms")
        results["aggregations"] = {
            "p50_ms": p50_agg,
            "p95_ms": p95_agg
        }

        # 9. Mixed Workload: Concurrency Sweep (1, 10, 40 clients)
        print(f"[{client.name}] Running Concurrent Read/Write Throughput Sweep...")
        mixed_results = {}
        duration = 5.0 # seconds to run each concurrency sweep
        
        for clients_count in [1, 10, 40]:
            print(f"[{client.name}] Running sweep with {clients_count} clients...")
            shared_results = {"queries_run": 0, "failures": 0}
            
            with ThreadPoolExecutor(max_workers=clients_count) as executor:
                futures = [
                    executor.submit(run_concurrent_worker, client, duration, nodes, shared_results)
                    for _ in range(clients_count)
                ]
                # Wait for all to finish
                for fut in as_completed(futures):
                    pass
            
            qps = shared_results["queries_run"] / duration
            print(f"[{client.name}] Clients={clients_count}: Throughput={qps:.2f} queries/sec (Failures: {shared_results['failures']})")
            mixed_results[f"clients_{clients_count}"] = {
                "throughput_qps": qps,
                "failures": shared_results["failures"]
            }
        results["mixed_workload"] = mixed_results

        # 10. Footprint
        footprint = client.get_storage_footprint()
        print(f"[{client.name}] Storage Footprint: {footprint}")
        results["footprint"] = footprint

    except Exception as e:
        print(f"[{client.name}] Error running benchmark workloads: {e}")
    finally:
        client.close()
        
    return results

def main():
    print("Graph Database Benchmarking Harness")
    print("Loading datasets...")
    nodes, edges = load_dataset_from_csv()
    
    clients = get_configured_clients()
    if not clients:
        print("No databases are configured in the .env file. Please check .env.example.")
        return
        
    print(f"Found {len(clients)} configured database clients.")
    
    raw_results = {}
    for client in clients:
        res = benchmark_client(client, nodes, edges)
        if res:
            raw_results[client.name] = res

    # Save to json file
    results_path = os.path.join(RESULTS_DIR, "raw_results.json")
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(raw_results, f, indent=4)
        
    print(f"\nAll benchmarks complete. Raw results written to {results_path}")

if __name__ == "__main__":
    main()
