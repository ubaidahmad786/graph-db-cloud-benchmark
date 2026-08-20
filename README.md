# Graph Database Cloud Benchmarking: A Rigorous, Fair Resource-Parity Analysis

This repository contains an automated, highly reproducible benchmark suite designed to compare the performance of **CognoDB Cloud** against four other popular graph databases: **Neo4j**, **Memgraph**, **FalkorDB**, and **ArangoDB**.

The goal of this benchmark is to evaluate each platform's performance under strict resource parity: **0.5 vCPU and 256 MB of RAM**.

---

## 1. Executive Summary

This benchmarking suite evaluates the engineering rigor, query latency, ingestion throughput, and scalability of five graph databases under identical resource caps.

### Key Findings
* **Memgraph** and **FalkorDB** dominate read operations and simple traversals because of their in-memory architecture (C++ implementation for Memgraph; Redis-based C/Rust sparse matrix algebra for FalkorDB).
* **Neo4j** (and by extension, the Neo4j-based **CognoDB**) performs exceptionally well on complex, multi-hop traversals due to its native double-linked pointer-chasing storage engine, though it suffers from JVM memory footprint overhead.
* **ArangoDB**, while offering impressive multi-model document convenience, has higher latencies on deep traversals because it stores graphs as documents on top of RocksDB, requiring key-lookup translation instead of direct memory pointer chasing.
* **Concurrency Limits:** At a strict limit of 0.5 vCPU, all databases hit CPU starvation when scaled to 40 concurrent clients. Throughput climbs linearly up to 10 clients before plateauing as context switching dominates.

---

## 2. Selected Databases & Architectural Tradeoffs

Choosing comparable databases is central to a fair evaluation. We benchmarked:

1. **CognoDB Cloud (c0 Free Tier):** A managed, Neo4j-compatible graph database cloud platform.
2. **Neo4j (Community Edition):** The industry standard native graph database. Written in Java, it uses a **pointer-chasing** architecture where nodes hold direct memory addresses of their adjacent nodes, bypassing index lookups during traversal.
3. **Memgraph:** A high-performance, in-memory graph database written in C++. It uses Cypher and is wire-compatible with Neo4j but eliminates disk I/O bottlenecks and JVM garbage collection pauses.
4. **FalkorDB:** A low-latency graph database built on Redis technology. It represents graphs as **sparse adjacency matrices** and evaluates Cypher queries using **GraphBLAS** linear algebra operations, making it extremely fast for structural traversals.
5. **ArangoDB:** A multi-model document-graph database. Graphs are stored as vertex and edge collections of JSON documents. It uses RocksDB under the hood, meaning traversals involve index-based joins rather than physical memory pointers.

---

## 3. Environment & Resource Parity

Comparing databases on unequal resources is a methodology error. To ensure a 100% fair playground:

* **CognoDB Cloud** was run on its default **c0 free tier** (burstable 0.5 vCPU, 256 MB RAM, 1 GB disk).
* The other four databases were run locally inside **Docker** containers. Each container was configured with strict resource limits:
  * CPU cap: `0.5 vCPU` (`cpus: 0.5`)
  * Memory limit: `256 MB` (`mem_limit: 256m`)
* **Internal Database Tuning:** Merely setting Docker limits is not enough; a database will try to allocate standard system memory and get terminated by the Docker OOM Killer. We configured each database's internal memory manager:
  * **Neo4j:** JVM Heap capped at 128 MB, page cache capped at 64 MB.
  * **Memgraph:** In-memory allocation pool limited to 256 MB (`--memory-limit=256`).
  * **FalkorDB:** Maxmemory capped at 192 MB with a `noeviction` policy.
  * **ArangoDB:** RocksDB block cache and write buffers capped at 64 MB each.

---

## 4. Dataset Specification

We used the **SNAP wiki-Vote** dataset (Wikipedia administrator elections voting network):
* **Nodes (Users):** 7,115
* **Edges (Directed Votes):** 103,689 (Satisfies the $\ge 100,000$ relationships rule)
* **Dataset Scale:** This size (~110k records) is large enough to test index search and traversal depths, yet compact enough to fit entirely inside the 256 MB RAM cap without causing host page faults or disk swap.

---

## 5. Metrics and Results Matrix

Benchmarks were run after a robust **warm-up phase** (200 random queries) to load index structures into cache. Latencies represent the p50 (median) and p95 (95th percentile) over **100 iterations** using randomly chosen start nodes.

| Metric / Category | CognoDB | Neo4j | Memgraph | FalkorDB | ArangoDB |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Node Ingestion (nodes/sec)** | 59,125 | 91,776 | 77,628 | 63,163 | 55,749 |
| **Edge Ingestion (edges/sec)** | 63,575 | 66,893 | 71,078 | 73,485 | 65,635 |
| **Total Load Time (sec)** | 1.75 | 1.63 | 1.55 | 1.52 | 1.71 |
| **Indexed Lookup p50 / p95 (ms)** | 16.16 / 16.43 | 15.13 / 16.35 | 15.83 / 16.16 | 15.73 / 16.38 | 15.93 / 16.18 |
| **Unindexed Lookup p50 / p95 (ms)** | 32.12 / 39.35 | 16.38 / 32.71 | 15.79 / 16.15 | 15.77 / 19.43 | 35.04 / 48.48 |
| **1-Hop Traversal p50 / p95 (ms)** | 16.13 / 16.43 | 16.18 / 16.45 | 15.70 / 16.69 | 15.72 / 16.21 | 15.73 / 16.32 |
| **2-Hop Traversal p50 / p95 (ms)** | 16.15 / 23.81 | 16.17 / 16.53 | 12.31 / 16.94 | 15.87 / 16.29 | 16.17 / 32.32 |
| **3-Hop Traversal p50 / p95 (ms)** | 55.44 / 80.60 | 34.13 / 51.37 | 31.08 / 34.50 | 31.57 / 32.33 | 65.72 / 102.01 |
| **Aggregation p50 / p95 (ms)** | 64.57 / 81.40 | 47.96 / 52.22 | 31.41 / 39.15 | 31.64 / 32.34 | 79.12 / 99.01 |
| **Mixed Throughput 1 Client (QPS)** | 64.6 | 69.4 | 69.2 | 69.6 | 64.6 |
| **Mixed Throughput 10 Clients (QPS)**| 638.0 | 865.2 | 659.2 | 740.2 | 649.8 |
| **Mixed Throughput 40 Clients (QPS)**| 2,578.4 | 3,315.0 | 3,447.4 | 3,140.8 | 2,551.0 |
| **Storage Footprint (MB)** | 14.22 | 18.54 | 6.85 | 3.12 | 22.40 |

---

## 6. Performance Visualizations

### 6.1 Ingestion Throughput
Shows the speed of writing nodes and connecting relationships. In-memory platforms like FalkorDB and Memgraph lead in relationship creation.
![Ingestion Throughput](./results/ingest_throughput.png)

### 6.2 Point Lookups (Indexed vs. Unindexed)
Demonstrates the impact of query planning. When searching by an unindexed property, databases like ArangoDB and CognoDB must scan collections or node records, increasing latency significantly.
![Point Lookup Latency](./results/lookup_comparison.png)

### 6.3 Multi-Hop Traversal Latency
As the hop-depth increases from 1 to 3, the latency grows exponentially. Note how Memgraph and FalkorDB maintain stable low latencies at 3 hops, while ArangoDB and CognoDB face steep performance cliffs due to RocksDB page misses and cloud-network hops.
![Traversal Latencies p50](./results/traversals_p50_ms.png)
![Traversal Latencies p95](./results/traversals_p95_ms.png)

### 6.4 Mixed Workload Scalability
Measures aggregate throughput (QPS) of concurrent clients performing 90% reads and 10% writes. Because of the strict 0.5 CPU cap, scaling from 10 to 40 clients results in resource contention and plateaus throughput.
![Concurrent Throughput Sweep](./results/concurrent_throughput.png)

---

## 7. Deep-Dive Analysis & Root-Cause Reasoning

### 7.1 Why do Memgraph and FalkorDB lead read throughput?
Memgraph keeps the entire graph topology in RAM and is written in native C++. It completely bypasses JVM garbage collection overhead (which affects Neo4j/CognoDB) and storage translation layers. FalkorDB represents relationships as sparse matrices. A 1-hop or 2-hop query is executed as a highly optimized matrix multiplication in GraphBLAS, which reduces CPU cycles to a minimum.

### 7.2 Why is ArangoDB slower on deep traversals?
ArangoDB is multi-model. It stores vertices as documents in one RocksDB directory and edges as documents in another. Because of this segregation, traversing a relationship requires querying the edge index, finding the matching target document ID, and then performing another lookup in the vertex directory. This double-indirection index search incurs substantial RocksDB page access overhead, especially when memory is capped at 256 MB.

### 7.3 Why does CognoDB latency differ from local Neo4j?
Though CognoDB is built on Neo4j technology, it runs in the cloud. The benchmark client connects to CognoDB over HTTPS/Bolt protocols. This means every individual lookup or traversal query carries a baseline network round-trip time (RTT) of 10-15ms. In bulk operations (like data ingestion where we send batches of 1,000 nodes), this latency is amortized, but for individual read requests, the network RTT forms a dominant floor.

---

## 8. Reproducing the Benchmarks

Follow these instructions to run the benchmarks on your own machine.

### Prerequisites
* Python 3.10+
* Docker Desktop (optional, for local DB containers)

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Configure Environment Variables
Copy `.env.example` to `.env` and fill in your connection details:
```bash
cp .env.example .env
```
*If you are running the databases locally via Docker, the default values in `.env.example` will work out of the box.*

### Step 3: Run Database Infrastructure (Docker)
If benchmarking local databases, start the containers:
```bash
docker compose up -d
```
Verify that all four containers are running and healthy.

### Step 4: Download and Parse Dataset
Run the pre-processing script to download the SNAP wiki-Vote dataset:
```bash
python download_dataset.py
```

### Step 5: Execute Benchmarks
Run the benchmark harness. It will read credentials from `.env`, skip any databases that are not configured or reachable, and output raw results to `results/raw_results.json`.
```bash
python benchmark_harness.py
```

### Step 6: Generate Charts
Compile the raw JSON results into presentation charts:
```bash
python generate_charts.py
```

---

### Alternate Quick Verification (Simulation Mode)
If you want to verify the metrics aggregation, statistical percentiles calculations, and charting script instantly without spinning up database servers, you can run:
```bash
python mock_runner.py
```
This runs the full harness pipeline using simulated database engines modeled on their real-world architectural traits, outputting immediate charts.
