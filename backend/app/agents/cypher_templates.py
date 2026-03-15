"""Pre-defined OpenCypher query templates for Neptune Lexical Graph.

Node labels: __Entity__, __Chunk__, __Statement__, __Fact__, __Topic__, __Source__
Edge types:  __RELATION__, __MENTIONED_IN__, __SUPPORTS__, __EXTRACTED_FROM__,
             __BELONGS_TO__, __NEXT__, __PREVIOUS__, __SUBJECT__, __OBJECT__
Entity properties: value, search_str, class
Relation edge property: value (e.g. 'HAS RISK', 'TRACKS', 'INVESTS IN')
"""

# 1. Entity-based: find all relationships for a named entity
ENTITY_RELATIONS = (
    "MATCH (etf:__Entity__)-[r:__RELATION__]-(related:__Entity__) "
    "WHERE etf.value CONTAINS $etf_name "
    "RETURN etf, r.value AS rel_type, related "
    "LIMIT 50"
)

# 2. Chunk-based: entities/topics extracted from a chunk
CHUNK_ENTITIES = (
    "MATCH (chunk:__Chunk__)-[r]->(entity) "
    "WHERE id(chunk) = $chunk_id "
    "RETURN chunk, type(r) AS rel_type, entity, labels(entity) AS entity_labels"
)

# 3. Source-based: all chunks and entities from a document
SOURCE_FULL = (
    "MATCH (source:__Source__)-[:__EXTRACTED_FROM__]-(chunk:__Chunk__)-[r]->(entity) "
    "WHERE source.ksd_fund_code = $fund_code "
    "RETURN source, chunk, type(r) AS rel_type, entity "
    "LIMIT 100"
)

# 4. Investment holdings via graph (relation edge value = HOLDS or INVESTS IN)
ETF_HOLDINGS = (
    "MATCH (etf:__Entity__)-[r:__RELATION__]->(stock:__Entity__) "
    "WHERE etf.value CONTAINS $etf_name "
    "AND (r.value = 'HOLDS' OR r.value = 'INVESTS IN') "
    "RETURN etf.value AS etf, stock.value AS stock, stock.`class` AS stock_type"
)

# 5. Multi-hop: ETF -> INVESTS IN -> sector/stock
ETF_HOLDING_SECTORS = (
    "MATCH (etf:__Entity__)-[r1:__RELATION__]->(target:__Entity__) "
    "WHERE etf.value CONTAINS $etf_name "
    "AND (r1.value = 'INVESTS IN' OR r1.value = 'BELONGS TO SECTOR') "
    "RETURN etf.value AS etf, r1.value AS rel, target.value AS target, target.`class` AS target_type"
)

# 6. Entity search (generic)
ENTITY_SEARCH = (
    "MATCH (n) WHERE n.value CONTAINS $name "
    "RETURN n, labels(n) AS labels "
    "LIMIT $limit"
)

# 7. Node statistics
NODE_STATS = "MATCH (n) RETURN labels(n) AS labels, count(n) AS cnt"
EDGE_STATS = "MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS cnt"
