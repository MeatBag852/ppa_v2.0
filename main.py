from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import uvicorn
import math

# ==========================================
# CORE PPA LOGIC (Book & Page Protocol)
# ==========================================

BOOK_BASE = 0x20000
PAGE_BASE = 0x4E00
GRID_SIZE = 20000
SUPER_BASE = GRID_SIZE * GRID_SIZE 
RESERVE_SIZE = 1000

def encode_token(n: int) -> str:
    """Converts Index -> Visual PPA Token"""
    if n == 0: return f"{chr(BOOK_BASE)}{chr(PAGE_BASE)}"
    result = []
    while n > 0:
        n, chunk = divmod(n, SUPER_BASE)
        book_idx, page_idx = divmod(chunk, GRID_SIZE)
        result.append(f"{chr(BOOK_BASE + book_idx)}{chr(PAGE_BASE + page_idx)}")
    return "".join(reversed(result))

def decode_token(s: str) -> int:
    """Converts Visual PPA Token -> Index"""
    n = 0
    for i in range(0, len(s), 2):
        book_val = ord(s[i]) - BOOK_BASE
        page_val = ord(s[i+1]) - PAGE_BASE
        n = n * SUPER_BASE + (book_val * GRID_SIZE) + page_val
    return n

def cantor_pair(k1: int, k2: int) -> int:
    return ((k1 + k2) * (k1 + k2 + 1)) // 2 + k2

def inverse_cantor(z: int):
    w = (math.isqrt(8 * z + 1) - 1) // 2
    t = (w * (w + 1)) // 2
    y = z - t
    x = w - y
    return x, y

def triple_encode(op_id: int, idx_a: int, idx_b: int) -> int:
    # Recursively encode: Pair(Op, Pair(A, B))
    payload = cantor_pair(idx_a, idx_b)
    raw = cantor_pair(op_id, payload)
    return raw + RESERVE_SIZE

def triple_decode(z: int):
    raw = z - RESERVE_SIZE
    op_id, payload = inverse_cantor(raw)
    idx_a, idx_b = inverse_cantor(payload)
    return op_id, idx_a, idx_b

# ==========================================
# API MODELS
# ==========================================

app = FastAPI(
    title="PPA Provenance API",
    description="The Black Box Recorder for Data. Mint tokens, combine them, and audit their history.",
    version="1.0.0"
)

class MintRequest(BaseModel):
    label: str
    value: float = 1.0

class CombineRequest(BaseModel):
    token_a: str
    token_b: str
    operation: str = "+"  # +, -, *, /

class AuditResponse(BaseModel):
    token: str
    value_approx: str
    history_depth: int
    provenance_tree: dict

# ==========================================
# ENDPOINTS
# ==========================================

@app.get("/")
def home():
    return {"status": "online", "message": "PPA Core v5 is running. Go to /docs to test."}

@app.post("/mint")
def mint_atom(req: MintRequest):
    """Creates a new Atomic PPA Token from raw data."""
    # In a real app, we'd hash the label to a stable index.
    # For this demo, we use a simple hash mod 1000 to keep it atomic.
    import hashlib
    h = int(hashlib.sha256(req.label.encode('utf-8')).hexdigest(), 16)
    atom_idx = h % RESERVE_SIZE
    
    token = encode_token(atom_idx)
    
    return {
        "status": "success",
        "type": "Atom",
        "token": token,
        "index_id": atom_idx
    }

@app.post("/combine")
def combine_tokens(req: CombineRequest):
    """Combines two tokens into a new historical artifact."""
    try:
        idx_a = decode_token(req.token_a)
        idx_b = decode_token(req.token_b)
        
        # Map op string to ID
        ops = {"+": 0, "-": 1, "*": 2, "/": 3}
        op_id = ops.get(req.operation, 0)
        
        # Perform PPA Math
        new_idx = triple_encode(op_id, idx_a, idx_b)
        new_token = encode_token(new_idx)
        
        return {
            "status": "success",
            "token": new_token,
            "parents": [req.token_a, req.token_b]
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/audit/{token}")
def audit_token(token: str):
    """Decodes the full history of a token."""
    try:
        root_idx = decode_token(token)
        
        def recursive_trace(idx, depth=0):
            if depth > 10: return {"type": "Truncated", "id": idx}
            
            if idx < RESERVE_SIZE:
                return {"type": "Atom", "id": idx}
            
            op_id, a_idx, b_idx = triple_decode(idx)
            op_map = {0: "ADD", 1: "SUB", 2: "MUL", 3: "DIV"}
            
            return {
                "type": "Composite",
                "operation": op_map.get(op_id, "UNKNOWN"),
                "children": [
                    recursive_trace(a_idx, depth+1),
                    recursive_trace(b_idx, depth+1)
                ]
            }
        
        tree = recursive_trace(root_idx)
        
        return {
            "token": token,
            "index_int": str(root_idx), # Return as string to avoid JS overflow
            "provenance_tree": tree
        }

    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid PPA Token")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)