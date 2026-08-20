import os
import gzip
import urllib.request
import csv

DATA_DIR = "data"
URL = "https://snap.stanford.edu/data/wiki-Vote.txt.gz"
GZ_PATH = os.path.join(DATA_DIR, "wiki-Vote.txt.gz")
NODES_CSV = os.path.join(DATA_DIR, "nodes.csv")
EDGES_CSV = os.path.join(DATA_DIR, "edges.csv")

def download_and_parse():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
        print(f"Created directory: {DATA_DIR}")

    # Step 1: Download SNAP wiki-Vote dataset
    if not os.path.exists(GZ_PATH):
        print(f"Downloading dataset from {URL}...")
        try:
            urllib.request.urlretrieve(URL, GZ_PATH)
            print("Download completed.")
        except Exception as e:
            print(f"Error downloading dataset: {e}")
            return None, None
    else:
        print("Dataset already downloaded.")

    # Step 2: Parse Gzip file
    print("Parsing dataset...")
    nodes = set()
    edges = []

    try:
        with gzip.open(GZ_PATH, 'rt', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                parts = line.split()
                if len(parts) == 2:
                    from_node, to_node = parts[0], parts[1]
                    nodes.add(from_node)
                    nodes.add(to_node)
                    edges.append((from_node, to_node))
    except Exception as e:
        print(f"Error parsing dataset: {e}")
        return None, None

    print(f"Dataset stats: Nodes={len(nodes)}, Edges (Relationships)={len(edges)}")

    # Step 3: Write to clean CSVs for easy inspection/loading
    print(f"Saving parsed data to CSVs...")
    with open(NODES_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["node_id"])
        for node in sorted(nodes, key=int):
            writer.writerow([node])

    with open(EDGES_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["from_node", "to_node"])
        for edge in edges:
            writer.writerow([edge[0], edge[1]])

    print("CSVs saved.")
    return sorted(list(nodes), key=int), edges

if __name__ == "__main__":
    download_and_parse()
