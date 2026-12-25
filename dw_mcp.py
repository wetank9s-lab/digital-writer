"""Local stdio MCP adapter. Run only after building a local index."""
import os
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from dw_retrieval import Index
mcp=FastMCP("digital-writer-retrieval-v03")
root=Path(os.environ.get("DW_ROOT",str(Path(__file__).resolve().parent)))
db=Path(os.environ.get("DW_DB",str(root/".dw-v03"/"index.sqlite")))
@mcp.tool()
def search_knowledge(query:str,k:int=10)->dict:
    """Search local unverified writing references by keyword, with source provenance."""
    if not db.is_file(): raise ValueError("Build the index first")
    idx=Index(db)
    try:return idx.search(query,k,os.environ.get("DW_EMBED_MODEL") or None,os.environ.get("DW_RERANK_MODEL") or None)
    finally:idx.close()
@mcp.tool()
def knowledge_status()->dict:
    """Return document, chunk and vector counts."""
    if not db.is_file():raise ValueError("Build the index first")
    idx=Index(db)
    try:return idx.status()
    finally:idx.close()
if __name__=="__main__":mcp.run(transport="stdio")
