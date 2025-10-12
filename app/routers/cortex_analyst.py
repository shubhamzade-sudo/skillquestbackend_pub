from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import snowflake.connector
import httpx
import pandas as pd
import logging

from app.core.settings import settings  # ✅ use centralized settings

# Router setup
router = APIRouter(
    prefix="/cortex",
    tags=["Cortex Analyst"]
)

# Snowflake configuration
SNOWFLAKE_CONFIG = {
    "account": settings.snowflake_account,
    "user": settings.snowflake_user,
    "password": settings.snowflake_password,
    "role": settings.snowflake_role,
    "warehouse": settings.snowflake_warehouse,
    "database": settings.snowflake_database,
    "schema": settings.snowflake_schema,
}

# Semantic model path (already provided by settings)
semantic_model_file = settings.semantic_model_path


# === Pydantic models ===
class QueryRequest(BaseModel):
    question: str


class SQLResult(BaseModel):
    query: str
    data: Optional[List[Dict[str, Any]]] = None
    error: Optional[str] = None


class QueryResponse(BaseModel):
    summary: List[str]
    sql_results: List[SQLResult]
    request_id: Optional[str]


@router.post("/ask", response_model=QueryResponse)
async def ask_cortex(request: QueryRequest):
    conn = None
    try:
        # === Connect to Snowflake ===
        conn = snowflake.connector.connect(**SNOWFLAKE_CONFIG)

        # === Prepare Cortex request ===
        body = {
            "messages": [
                {"role": "user", "content": [{"type": "text", "text": request.question}]}
            ],
            "semantic_model_file": semantic_model_file,
        }

        headers = {
            "Authorization": f'Snowflake Token="{conn.rest.token}"',
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        url = f"https://{SNOWFLAKE_CONFIG['account']}.snowflakecomputing.com/api/v2/cortex/analyst/message"

        # === Make async call to Snowflake Cortex ===
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=body, headers=headers)

        if resp.status_code != 200:
            raise HTTPException(status_code=resp.status_code, detail=f"Cortex API error: {resp.text}")

        data = resp.json()
        message = data.get("message", {})
        content = message.get("content", [])
        request_id = resp.headers.get("X-Snowflake-Request-Id")

        response = QueryResponse(summary=[], sql_results=[], request_id=request_id)

        # === Parse Cortex response ===
        for item in content:
            if item.get("type") == "text":
                response.summary.append(item.get("text"))

            elif item.get("type") == "sql":
                sql = item.get("statement")
                try:
                    cursor = conn.cursor()
                    cursor.execute(sql)
                    columns = [desc[0] for desc in cursor.description]
                    results = cursor.fetchall()

                    records = (
                        pd.DataFrame(results, columns=columns)
                        .replace({pd.NA: None})
                        .to_dict("records")
                        if results else []
                    )

                    response.sql_results.append(SQLResult(query=sql, data=records))
                except Exception as e:
                    response.sql_results.append(SQLResult(query=sql, error=str(e)))

        return response

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            conn.close()
