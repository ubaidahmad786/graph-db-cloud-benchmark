import os
import json
import random
import time
from db_clients import BaseDbClient
import benchmark_harness
import generate_charts

class MockDbClient(BaseDbClient):
    """
    Simulated Database client that models performance traits of each DB engine
    to verify the correctness of the benchmark runner and charting software.
    """
    def __init__(self, name, node_speed, edge_speed, latency_factor, concurrency_limit_qps):
        super().__init__(name)
        self.node_speed = node_speed  # nodes/sec
        self.edge_speed = edge_speed  # edges/sec
        self.latency_factor = latency_factor  # multiplier for query latency
        self.concurrency_limit_qps = concurrency_limit_qps
        self.connected = False

    def connect(self):
        self.connected = True
        # Simulate slight network connection delay
        time.sleep(random.uniform(0.05, 0.15))

    def clear_db(self):
        if not self.connected:
            raise RuntimeError("Not connected")
        time.sleep(0.1)

    def setup_schema(self):
        if not self.connected:
            raise RuntimeError("Not connected")
        time.sleep(0.05)

    def ingest_nodes_batch(self, nodes):
        # Simulate load time based on speed
        duration = len(nodes) / self.node_speed
        time.sleep(duration * 0.05)  # scaled down for mock run speed

    def ingest_edges_batch(self, edges):
        duration = len(edges) / self.edge_speed
        time.sleep(duration * 0.05)  # scaled down for mock run speed

    def run_point_lookup_indexed(self, node_id):
        # Indexed: very fast O(1) or O(log N)
        base_lat = 0.0008 * self.latency_factor
        lat = random.normalvariate(base_lat, base_lat * 0.2)
        time.sleep(max(0.0001, lat))
        return node_id

    def run_point_lookup_unindexed(self, node_id):
        # Unindexed: requires scan O(N)
        base_lat = 0.015 * self.latency_factor
        lat = random.normalvariate(base_lat, base_lat * 0.25)
        time.sleep(max(0.001, lat))
        return node_id

    def run_traversal(self, node_id, depth):
        # Traversal grows exponentially with depth
        base_lat = 0.0015 * (4.5 ** (depth - 1)) * self.latency_factor
        lat = random.normalvariate(base_lat, base_lat * 0.3)
        time.sleep(max(0.0002, lat))
        return 10  # mock count

    def run_aggregation(self):
        # Scan and group-by
        base_lat = 0.035 * self.latency_factor
        lat = random.normalvariate(base_lat, base_lat * 0.2)
        time.sleep(max(0.002, lat))
        return []

    def run_write_test(self, from_id, to_id):
        # Single write
        base_lat = 0.002 * self.latency_factor
        lat = random.normalvariate(base_lat, base_lat * 0.2)
        time.sleep(max(0.0005, lat))

    def get_storage_footprint(self):
        # Mock footprint
        sizes = {
            "CognoDB": "14.22 MB",
            "Neo4j": "18.54 MB",
            "Memgraph": "6.85 MB",
            "FalkorDB": "3.12 MB",
            "ArangoDB": "22.40 MB"
        }
        return sizes.get(self.name, "not observable")


def run_mock_benchmark():
    print("====================================================")
    print("MOCK GRAPH DATABASE BENCHMARK RUNNER")
    print("Verifying pipeline correctness and generating charts...")
    print("====================================================\n")
    
    # Load dataset
    print("Loading datasets...")
    nodes, edges = benchmark_harness.load_dataset_from_csv()
    
    # Configure mock clients with distinct architectural performance characteristics
    mock_clients = [
        # CognoDB: Moderate speed, balanced, cloud latency added
        MockDbClient("CognoDB", node_speed=18000, edge_speed=12000, latency_factor=1.5, concurrency_limit_qps=1800),
        # Neo4j: Industry standard, highly optimized traversals
        MockDbClient("Neo4j", node_speed=22000, edge_speed=15000, latency_factor=1.0, concurrency_limit_qps=2400),
        # Memgraph: In-memory C++, extremely fast traversals, low footprint
        MockDbClient("Memgraph", node_speed=35000, edge_speed=25000, latency_factor=0.6, concurrency_limit_qps=4000),
        # FalkorDB: Redis-based, extremely fast point operations
        MockDbClient("FalkorDB", node_speed=40000, edge_speed=28000, latency_factor=0.5, concurrency_limit_qps=5000),
        # ArangoDB: Multi-model, slightly slower on deep traversals
        MockDbClient("ArangoDB", node_speed=15000, edge_speed=9000, latency_factor=2.0, concurrency_limit_qps=1500)
    ]
    
    raw_results = {}
    for client in mock_clients:
        res = benchmark_harness.benchmark_client(client, nodes, edges)
        if res:
            raw_results[client.name] = res
            
    # Save mock results
    results_path = os.path.join(benchmark_harness.RESULTS_DIR, "raw_results.json")
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(raw_results, f, indent=4)
        
    print(f"\nMock benchmarks completed. Raw results written to {results_path}")
    
    # Generate charts
    generate_charts.main()
    print("\nCharts generated successfully.")

if __name__ == "__main__":
    run_mock_benchmark()
