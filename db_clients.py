import time
import os
from neo4j import GraphDatabase
from falkordb import FalkorDB
from arango import ArangoClient
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class BaseDbClient:
    def __init__(self, name):
        self.name = name

    def connect(self):
        raise NotImplementedError()

    def close(self):
        pass

    def clear_db(self):
        raise NotImplementedError()

    def setup_schema(self):
        raise NotImplementedError()

    def ingest_nodes_batch(self, nodes):
        raise NotImplementedError()

    def ingest_edges_batch(self, edges):
        raise NotImplementedError()

    def run_point_lookup_indexed(self, node_id):
        raise NotImplementedError()

    def run_point_lookup_unindexed(self, node_id):
        raise NotImplementedError()

    def run_traversal(self, node_id, depth):
        raise NotImplementedError()

    def run_aggregation(self):
        raise NotImplementedError()

    def run_write_test(self, from_id, to_id):
        raise NotImplementedError()

    def get_storage_footprint(self):
        return "not observable"


class BoltDbClient(BaseDbClient):
    """
    Client for Neo4j-compatible databases (CognoDB, Neo4j, Memgraph) using Bolt protocol.
    """
    def __init__(self, name, uri, username, password):
        super().__init__(name)
        self.uri = uri
        self.username = username
        self.password = password
        self.driver = None

    def connect(self):
        if not self.uri:
            raise ValueError(f"Connection URI for {self.name} is not set.")
        # Some platforms like Memgraph cloud or local may not require auth or use custom settings
        auth = (self.username, self.password) if self.username or self.password else None
        self.driver = GraphDatabase.driver(self.uri, auth=auth)
        # Test connection
        with self.driver.session() as session:
            session.run("RETURN 1")

    def close(self):
        if self.driver:
            self.driver.close()

    def clear_db(self):
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")

    def setup_schema(self):
        with self.driver.session() as session:
            if self.name.lower() == "memgraph":
                # Memgraph uses older constraint syntax
                try:
                    session.run("CREATE CONSTRAINT ON (u:User) ASSERT u.id IS UNIQUE")
                except Exception as e:
                    print(f"[{self.name}] Constraint might already exist: {e}")
            else:
                # CognoDB / Neo4j 5.x+
                try:
                    session.run("CREATE CONSTRAINT user_id_unique IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE")
                except Exception as e:
                    try:
                        # Fallback for other Bolt-compatible DBs
                        session.run("CREATE CONSTRAINT ON (u:User) ASSERT u.id IS UNIQUE")
                    except Exception as e2:
                        print(f"[{self.name}] Constraint setup warning: {e2}")

    def ingest_nodes_batch(self, nodes):
        # nodes is a list of node_ids
        query = """
        UNWIND $batch AS row
        CREATE (u:User {id: row.id, temp_id: row.id})
        """
        batch_data = [{"id": n} for n in nodes]
        with self.driver.session() as session:
            session.run(query, batch=batch_data)

    def ingest_edges_batch(self, edges):
        # edges is a list of tuples (from_id, to_id)
        query = """
        UNWIND $batch AS row
        MATCH (f:User {id: row.from}), (t:User {id: row.to})
        CREATE (f)-[:VOTED_FOR]->(t)
        """
        batch_data = [{"from": e[0], "to": e[1]} for e in edges]
        with self.driver.session() as session:
            session.run(query, batch=batch_data)

    def run_point_lookup_indexed(self, node_id):
        # Uses unique property index on 'id'
        query = "MATCH (u:User {id: $id}) RETURN u.id"
        with self.driver.session() as session:
            result = session.run(query, id=node_id)
            record = result.single()
            return record[0] if record else None

    def run_point_lookup_unindexed(self, node_id):
        # Uses unindexed property 'temp_id'
        query = "MATCH (u:User {temp_id: $id}) RETURN u.id"
        with self.driver.session() as session:
            result = session.run(query, id=node_id)
            record = result.single()
            return record[0] if record else None

    def run_traversal(self, node_id, depth):
        # Depth 1, 2, or 3
        if depth == 1:
            query = "MATCH (n:User {id: $id})-[:VOTED_FOR]->(m1) RETURN count(m1)"
        elif depth == 2:
            query = "MATCH (n:User {id: $id})-[:VOTED_FOR]->(m1)-[:VOTED_FOR]->(m2) RETURN count(m2)"
        elif depth == 3:
            query = "MATCH (n:User {id: $id})-[:VOTED_FOR]->(m1)-[:VOTED_FOR]->(m2)-[:VOTED_FOR]->(m3) RETURN count(m3)"
        else:
            raise ValueError("Supported depths: 1, 2, 3")
        
        with self.driver.session() as session:
            result = session.run(query, id=node_id)
            record = result.single()
            return record[0] if record else 0

    def run_aggregation(self):
        # Count / group-by: Top 10 users by outbound vote degree
        query = """
        MATCH (n:User)-[r:VOTED_FOR]->()
        RETURN n.id, count(r) AS degree
        ORDER BY degree DESC
        LIMIT 10
        """
        with self.driver.session() as session:
            result = session.run(query)
            return list(result)

    def run_write_test(self, from_id, to_id):
        # Create relation between two nodes (representing write workload)
        query = """
        MATCH (f:User {id: $from}), (t:User {id: $to})
        CREATE (f)-[:VOTED_FOR]->(t)
        """
        with self.driver.session() as session:
            session.run(query, {"from": from_id, "to": to_id})


class FalkorDbClient(BaseDbClient):
    """
    Client for FalkorDB (Redis-based) using FalkorDB python package.
    """
    def __init__(self, name, host, port, password):
        super().__init__(name)
        self.host = host
        self.port = int(port) if port else 6379
        self.password = password
        self.db = None
        self.graph = None

    def connect(self):
        self.db = FalkorDB(host=self.host, port=self.port, password=self.password)
        # Select graph 'wiki_vote'
        self.graph = self.db.select_graph("wiki_vote")
        # Run a simple query to verify connection
        self.graph.query("RETURN 1")

    def clear_db(self):
        try:
            self.graph.delete()
        except Exception:
            # Graph might not exist yet, which is fine
            pass
        # Re-initialize/select the graph
        self.graph = self.db.select_graph("wiki_vote")

    def setup_schema(self):
        # FalkorDB supports index creation on node properties
        try:
            self.graph.query("CREATE INDEX ON :User(id)")
        except Exception as e:
            print(f"[{self.name}] Index creation failed: {e}")

    def ingest_nodes_batch(self, nodes):
        # FalkorDB does not have UNWIND support identical to Neo4j in older versions,
        # but we can construct a single CREATE statement or use batch query.
        # Constructing multiple CREATE statements in a single query is very fast.
        statements = []
        for n in nodes:
            statements.append(f"CREATE (:User {{id: '{n}', temp_id: '{n}'}})")
        query = " ".join(statements)
        self.graph.query(query)

    def ingest_edges_batch(self, edges):
        # Link existing nodes
        # To make it fast, we compile multiple matches and creates into one query block.
        statements = []
        for i, (f, t) in enumerate(edges):
            statements.append(f"MATCH (f{i}:User {{id: '{f}'}}), (t{i}:User {{id: '{t}'}}) CREATE (f{i})-[:VOTED_FOR]->(t{i})")
        query = " ".join(statements)
        self.graph.query(query)

    def run_point_lookup_indexed(self, node_id):
        query = f"MATCH (u:User {{id: '{node_id}'}}) RETURN u.id"
        result = self.graph.query(query)
        return result.result_set[0][0] if result.result_set else None

    def run_point_lookup_unindexed(self, node_id):
        query = f"MATCH (u:User {{temp_id: '{node_id}'}}) RETURN u.id"
        result = self.graph.query(query)
        return result.result_set[0][0] if result.result_set else None

    def run_traversal(self, node_id, depth):
        if depth == 1:
            query = f"MATCH (n:User {{id: '{node_id}'}})-[:VOTED_FOR]->(m1) RETURN count(m1)"
        elif depth == 2:
            query = f"MATCH (n:User {{id: '{node_id}'}})-[:VOTED_FOR]->(m1)-[:VOTED_FOR]->(m2) RETURN count(m2)"
        elif depth == 3:
            query = f"MATCH (n:User {{id: '{node_id}'}})-[:VOTED_FOR]->(m1)-[:VOTED_FOR]->(m2)-[:VOTED_FOR]->(m3) RETURN count(m3)"
        else:
            raise ValueError("Supported depths: 1, 2, 3")
        
        result = self.graph.query(query)
        return result.result_set[0][0] if result.result_set else 0

    def run_aggregation(self):
        query = """
        MATCH (n:User)-[r:VOTED_FOR]->()
        RETURN n.id, count(r) AS degree
        ORDER BY degree DESC
        LIMIT 10
        """
        result = self.graph.query(query)
        return result.result_set

    def run_write_test(self, from_id, to_id):
        query = f"MATCH (f:User {{id: '{from_id}'}}), (t:User {{id: '{to_id}'}}) CREATE (f)-[:VOTED_FOR]->(t)"
        self.graph.query(query)


class ArangoDbClient(BaseDbClient):
    """
    Client for ArangoDB using python-arango package.
    """
    def __init__(self, name, url, username, password, db_name):
        super().__init__(name)
        self.url = url
        self.username = username
        self.password = password
        self.db_name = db_name
        self.client = None
        self.db = None
        self.graph = None
        self.vertices = None
        self.edges = None

    def connect(self):
        if not self.url:
            raise ValueError(f"Connection URL for {self.name} is not set.")
        self.client = ArangoClient(hosts=self.url)
        self.db = self.client.db(self.db_name, username=self.username, password=self.password)
        # Test connection
        self.db.version()

    def clear_db(self):
        # Remove collections if they exist to clear completely
        if self.db.has_graph("wiki_vote"):
            self.db.delete_graph("wiki_vote", drop_collections=True)
        if self.db.has_collection("User"):
            self.db.delete_collection("User")
        if self.db.has_collection("VOTED_FOR"):
            self.db.delete_collection("VOTED_FOR")

        # Re-create collections and graph
        self.db.create_graph("wiki_vote")
        self.graph = self.db.graph("wiki_vote")
        self.vertices = self.graph.create_vertex_collection("User")
        self.edges = self.graph.create_edge_definition(
            edge_collection="VOTED_FOR",
            from_vertex_collections=["User"],
            to_vertex_collections=["User"]
        )

    def setup_schema(self):
        # ArangoDB automatically indexes '_key' (which is the node id).
        # To perform unindexed lookups, we use 'temp_id' which is NOT indexed.
        # We don't need to do anything here since '_key' and edge '_from'/'_to' are indexed by default!
        pass

    def ingest_nodes_batch(self, nodes):
        # nodes is a list of node_ids
        docs = [{"_key": n, "id": n, "temp_id": n} for n in nodes]
        self.db.collection("User").insert_many(docs)

    def ingest_edges_batch(self, edges):
        # edges is a list of tuples (from_id, to_id)
        # ArangoDB edges require format: _from = "User/from_id", _to = "User/to_id"
        docs = [{"_from": f"User/{e[0]}", "_to": f"User/{e[1]}"} for e in edges]
        self.db.collection("VOTED_FOR").insert_many(docs)

    def run_point_lookup_indexed(self, node_id):
        # Lookup by key (primary index)
        doc = self.db.collection("User").get(node_id)
        return doc["id"] if doc else None

    def run_point_lookup_unindexed(self, node_id):
        # Lookup by unindexed property temp_id
        query = "FOR u IN User FILTER u.temp_id == @id RETURN u.id"
        cursor = self.db.aql.execute(query, bind_vars={"id": node_id})
        res = list(cursor)
        return res[0] if res else None

    def run_traversal(self, node_id, depth):
        # AQL Traversal
        query = f"RETURN LENGTH(FOR v IN {depth}..{depth} OUTBOUND @startId VOTED_FOR RETURN 1)"
        cursor = self.db.aql.execute(query, bind_vars={"startId": f"User/{node_id}"})
        res = list(cursor)
        return res[0] if res else 0

    def run_aggregation(self):
        # Top 10 users by degree (number of outbound votes)
        query = """
        FOR doc IN VOTED_FOR
          COLLECT fromNode = doc._from WITH COUNT INTO count
          SORT count DESC
          LIMIT 10
          RETURN { user: fromNode, degree: count }
        """
        cursor = self.db.aql.execute(query)
        return list(cursor)

    def run_write_test(self, from_id, to_id):
        edge_doc = {"_from": f"User/{from_id}", "_to": f"User/{to_id}"}
        self.db.collection("VOTED_FOR").insert(edge_doc)

    def get_storage_footprint(self):
        try:
            # Return collections statistics
            user_stats = self.db.collection("User").statistics()
            edge_stats = self.db.collection("VOTED_FOR").statistics()
            total_size_bytes = user_stats.get("figures", {}).get("datafiles", {}).get("fileSize", 0) + \
                               edge_stats.get("figures", {}).get("datafiles", {}).get("fileSize", 0)
            if total_size_bytes == 0:
                # Try fallback attributes
                total_size_bytes = user_stats.get("count", 0) * 100 + edge_stats.get("count", 0) * 100 # approximation if not exposed
            return f"{total_size_bytes / (1024 * 1024):.2f} MB"
        except Exception:
            return "not observable"
