import os
import json
import matplotlib.pyplot as plt
import numpy as np

RESULTS_DIR = "results"
RAW_RESULTS_FILE = os.path.join(RESULTS_DIR, "raw_results.json")

# Professional, modern color palette
DB_COLORS = {
    "CognoDB": "#3B82F6",   # Sleek Blue
    "Neo4j": "#10B981",     # Teal/Green
    "Memgraph": "#F59E0B",  # Warm Amber
    "FalkorDB": "#EF4444",  # Coral Red
    "ArangoDB": "#8B5CF6"   # Royal Purple
}

def load_results():
    if not os.path.exists(RAW_RESULTS_FILE):
        print(f"Error: {RAW_RESULTS_FILE} not found. Run benchmark_harness.py first.")
        return None
    with open(RAW_RESULTS_FILE, "r") as f:
        return json.load(f)

def setup_plot_style():
    plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
    plt.rcParams['font.family'] = 'sans-serif'
    plt.rcParams['font.sans-serif'] = ['Helvetica', 'Arial', 'DejaVu Sans']
    plt.rcParams['axes.edgecolor'] = '#E5E7EB'
    plt.rcParams['axes.linewidth'] = 0.8
    plt.rcParams['grid.color'] = '#F3F4F6'

def plot_ingestion_throughput(data):
    fig, ax = plt.subplots(figsize=(8, 5))
    dbs = list(data.keys())
    
    # We want to show node and edge throughputs in a grouped bar chart
    node_tps = [data[db]["ingest"]["node_throughput_sec"] for db in dbs]
    edge_tps = [data[db]["ingest"]["edge_throughput_sec"] for db in dbs]
    
    x = np.arange(len(dbs))
    width = 0.35
    
    rects1 = ax.bar(x - width/2, node_tps, width, label='Nodes Ingestion', color='#60A5FA')
    rects2 = ax.bar(x + width/2, edge_tps, width, label='Edges Ingestion', color='#34D399')
    
    ax.set_ylabel('Throughput (records/sec)', fontsize=11, fontweight='semibold', color='#374151')
    ax.set_title('Data Ingestion Throughput (Higher is Better)', fontsize=13, fontweight='bold', pad=15, color='#1F2937')
    ax.set_xticks(x)
    ax.set_xticklabels(dbs, fontsize=10, fontweight='semibold')
    ax.legend(frameon=True, facecolor='white', edgecolor='#E5E7EB')
    
    # Add values on top of bars
    def autolabel(rects):
        for rect in rects:
            height = rect.get_height()
            ax.annotate(f'{height:.0f}',
                        xy=(rect.get_x() + rect.get_width() / 2, height),
                        xytext=(0, 3),  # 3 points vertical offset
                        textcoords="offset points",
                        ha='center', va='bottom', fontsize=8, color='#4B5563')
            
    autolabel(rects1)
    autolabel(rects2)
    
    plt.tight_layout()
    plt.savefig(os.path.join(RESULTS_DIR, "ingest_throughput.png"), dpi=300)
    plt.close()
    print("Generated: ingest_throughput.png")

def plot_traversal_latencies(data):
    dbs = list(data.keys())
    hops = ['hop_1', 'hop_2', 'hop_3']
    hop_labels = ['1-Hop', '2-Hop', '3-Hop']
    
    # We will plot p50 and p95 latencies for each DB across hops
    for percentile in ['p50_ms', 'p95_ms']:
        fig, ax = plt.subplots(figsize=(8, 5))
        
        # Grouped bar chart: x-axis is hop depth, groups are databases
        x = np.arange(len(hops))
        width = 0.15
        
        for i, db in enumerate(dbs):
            latencies = []
            for hop in hops:
                # Some hops might have failed or been skipped, default to 0
                val = data[db]["traversals"].get(hop, {}).get(percentile, 0.0)
                latencies.append(val)
                
            offset = (i - len(dbs)/2 + 0.5) * width
            ax.bar(x + offset, latencies, width, label=db, color=DB_COLORS.get(db, "#9CA3AF"))
            
        pct_name = "p50 (Median)" if percentile == "p50_ms" else "p95 (95th Percentile)"
        ax.set_ylabel('Latency (ms) - Log Scale', fontsize=11, fontweight='semibold', color='#374151')
        ax.set_yscale('log') # Log scale because traversals can grow exponentially
        ax.set_title(f'Multi-Hop Traversal Latency: {pct_name} (Lower is Better)', fontsize=13, fontweight='bold', pad=15, color='#1F2937')
        ax.set_xticks(x)
        ax.set_xticklabels(hop_labels, fontsize=10, fontweight='semibold')
        ax.legend(frameon=True, facecolor='white', edgecolor='#E5E7EB')
        
        plt.tight_layout()
        plt.savefig(os.path.join(RESULTS_DIR, f"traversals_{percentile}.png"), dpi=300)
        plt.close()
        print(f"Generated: traversals_{percentile}.png")

def plot_lookup_latencies(data):
    fig, ax = plt.subplots(figsize=(8, 5))
    dbs = list(data.keys())
    
    # Compare indexed vs unindexed p95 lookups
    idx_p95 = [data[db]["lookups"]["indexed_p95_ms"] for db in dbs]
    unidx_p95 = [data[db]["lookups"]["unindexed_p95_ms"] for db in dbs]
    
    x = np.arange(len(dbs))
    width = 0.35
    
    rects1 = ax.bar(x - width/2, idx_p95, width, label='Indexed (p95)', color='#10B981')
    rects2 = ax.bar(x + width/2, unidx_p95, width, label='Unindexed (p95)', color='#F59E0B')
    
    ax.set_ylabel('Latency (ms) - Log Scale', fontsize=11, fontweight='semibold', color='#374151')
    ax.set_yscale('log')
    ax.set_title('Point Lookup Latency: Indexed vs Unindexed p95 (Lower is Better)', fontsize=13, fontweight='bold', pad=15, color='#1F2937')
    ax.set_xticks(x)
    ax.set_xticklabels(dbs, fontsize=10, fontweight='semibold')
    ax.legend(frameon=True, facecolor='white', edgecolor='#E5E7EB')
    
    # Label height helper
    def autolabel_log(rects):
        for rect in rects:
            height = rect.get_height()
            ax.annotate(f'{height:.2f}ms',
                        xy=(rect.get_x() + rect.get_width() / 2, height),
                        xytext=(0, 3),
                        textcoords="offset points",
                        ha='center', va='bottom', fontsize=8, color='#4B5563')
            
    autolabel_log(rects1)
    autolabel_log(rects2)
    
    plt.tight_layout()
    plt.savefig(os.path.join(RESULTS_DIR, "lookup_comparison.png"), dpi=300)
    plt.close()
    print("Generated: lookup_comparison.png")

def plot_concurrent_throughput_sweep(data):
    fig, ax = plt.subplots(figsize=(8, 5))
    dbs = list(data.keys())
    concurrencies = [1, 10, 40]
    
    for db in dbs:
        throughputs = []
        for c in concurrencies:
            val = data[db]["mixed_workload"].get(f"clients_{c}", {}).get("throughput_qps", 0.0)
            throughputs.append(val)
            
        ax.plot(concurrencies, throughputs, marker='o', linewidth=2, label=db, color=DB_COLORS.get(db, "#9CA3AF"))
        
    ax.set_xlabel('Concurrent Clients', fontsize=11, fontweight='semibold', color='#374151')
    ax.set_ylabel('Throughput (Queries/sec)', fontsize=11, fontweight='semibold', color='#374151')
    ax.set_title('Mixed Read/Write Workload Scalability (Higher is Better)', fontsize=13, fontweight='bold', pad=15, color='#1F2937')
    ax.set_xticks(concurrencies)
    ax.legend(frameon=True, facecolor='white', edgecolor='#E5E7EB')
    
    plt.tight_layout()
    plt.savefig(os.path.join(RESULTS_DIR, "concurrent_throughput.png"), dpi=300)
    plt.close()
    print("Generated: concurrent_throughput.png")

def main():
    print("Generating Benchmark charts from results...")
    data = load_results()
    if not data:
        return
        
    setup_plot_style()
    plot_ingestion_throughput(data)
    plot_traversal_latencies(data)
    plot_lookup_latencies(data)
    plot_concurrent_throughput_sweep(data)
    print("All charts generated successfully in the 'results/' directory.")

if __name__ == "__main__":
    main()
