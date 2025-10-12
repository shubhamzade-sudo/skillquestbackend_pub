from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import snowflake.connector
import httpx
import logging
import pandas as pd
from typing import List, Dict, Any, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Cortex Analyst API")

# === Snowflake Configuration ===
ACCOUNT = "AISZQHY-YD24543"
USER = "adithyamule"
PASSWORD = "Radhakishori@123"
ROLE = "CORTEX_USER_ROLE"
WAREHOUSE = "CORTEX_ANALYST_WH"
DATABASE = "EMPLOYEE_DATABASE"
SCHEMA = "EMPLOYEE_SCHEMA"
STAGE = "RAW_DATA"
FILE = 'employee_semantic_file_1_v2.yaml'

semantic_model_file = f'@"{DATABASE}"."{SCHEMA}"."{STAGE}"/{FILE}'

# === Request/Response Models ===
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

@app.post("/ask", response_model=QueryResponse)
async def ask_cortex(request: QueryRequest):
    conn = None
    logger.info(f"Received question: {request.question}")
    
    try:
        # 1️⃣ Connect to Snowflake
        logger.info("Connecting to Snowflake...")
        conn = snowflake.connector.connect(
            user=USER,
            password=PASSWORD,
            account=ACCOUNT,
            role=ROLE,
            warehouse=WAREHOUSE,
            database=DATABASE,
            schema=SCHEMA,
        )
        
        if not conn.is_closed():
            logger.info("Successfully connected to Snowflake")
        else:
            raise HTTPException(status_code=500, detail="Failed to connect to Snowflake")

        # 2️⃣ Prepare Cortex request payload
        body = {
            "messages": [{"role": "user", "content": [{"type": "text", "text": request.question}]}],
            "semantic_model_file": semantic_model_file,
        }

        # Fix: Revert back to Snowflake Token format
        headers = {
            "Authorization": f'Snowflake Token="{conn.rest.token}"',
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "CortexAnalystClient/1.0"
        }

        url = f"https://{ACCOUNT}.snowflakecomputing.com/api/v2/cortex/analyst/message"

        # 3️⃣ Send request to Cortex Analyst with timeout and verify SSL
        logger.info("Sending request to Cortex Analyst...")
        async with httpx.AsyncClient(timeout=30.0, verify=True) as client:
            try:
                resp = await client.post(
                    url,
                    json=body,
                    headers=headers,
                    follow_redirects=True
                )
                logger.info(f"Raw response: {resp.text}")  # Added raw response logging
                
            except httpx.TimeoutException as e:
                logger.error(f"Request timed out: {str(e)}")
                raise HTTPException(status_code=504, detail="Request to Cortex API timed out")
                
            except httpx.RequestError as e:
                logger.error(f"Request failed: {str(e)}")
                raise HTTPException(status_code=502, detail=f"Request to Cortex API failed: {str(e)}")

        logger.info(f"Cortex API response status: {resp.status_code}")

        if resp.status_code != 200:
            error_detail = f"Cortex API error: {resp.text}"
            logger.error(error_detail)
            raise HTTPException(status_code=resp.status_code, detail=error_detail)

        data = resp.json()
        message = data.get("message", {})
        content = message.get("content", [])
        request_id = resp.headers.get("X-Snowflake-Request-Id")

        # 4️⃣ Process content and run SQL if provided
        response = QueryResponse(
            summary=[],
            sql_results=[],
            request_id=request_id
        )

        for item in content:
            if item.get("type") == "text":
                response.summary.append(item.get("text"))
                logger.info(f"Added summary text: {item.get('text')}")

            elif item.get("type") == "sql":
                sql = item.get("statement")
                logger.info(f"Executing SQL: {sql}")
                try:
                    cursor = conn.cursor()
                    cursor.execute(sql)
                    
                    # Convert results to pandas DataFrame
                    columns = [desc[0] for desc in cursor.description]
                    results = cursor.fetchall()
                    
                    if results:
                        df = pd.DataFrame(results, columns=columns)
                        # Convert DataFrame to records
                        records = df.replace({pd.NA: None}).to_dict('records')
                    else:
                        records = []

                    response.sql_results.append(SQLResult(
                        query=sql,
                        data=records
                    ))
                    logger.info(f"SQL execution successful, returned {len(records)} rows")
                    
                except Exception as e:
                    error_msg = f"SQL execution error: {str(e)}"
                    logger.error(error_msg)
                    response.sql_results.append(SQLResult(
                        query=sql,
                        error=error_msg
                    ))

        return response

    except Exception as e:
        error_msg = f"Unexpected error: {str(e)}"
        logger.error(error_msg)
        raise HTTPException(status_code=500, detail=error_msg)

    finally:
        if conn:
            conn.close()
            logger.info("Snowflake connection closed")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("snow:app", host="0.0.0.0", port=8000, reload=True)