"""
MCP Server to retrieve Promised Receipt Date from Business Central
Run:
    uv run bc_po_mcp_server.py
"""

import os
import requests
from mcp.server.fastmcp import FastMCP
try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None

if load_dotenv:
    # Load local .env for development (ignored by git)
    load_dotenv()

mcp = FastMCP("BC-PurchaseOrder-Tools", json_response=True)


# -----------------------------
#  CONFIG
# -----------------------------
BC_TENANT_ID = os.getenv("BC_TENANT_ID")
BC_ENVIRONMENT = os.getenv("BC_ENVIRONMENT", "Production")          # Or "Sandbox"
BC_COMPANY_ID = os.getenv("BC_COMPANY_ID")    # GUID
BC_CLIENT_ID = os.getenv("BC_CLIENT_ID")
BC_CLIENT_SECRET = os.getenv("BC_CLIENT_SECRET")
BC_SCOPE = os.getenv("BC_SCOPE", "https://api.businesscentral.dynamics.com/.default")

AUTH_URL = f"https://login.microsoftonline.com/{BC_TENANT_ID}/oauth2/v2.0/token"

BASE_URL = (
    f"https://api.businesscentral.dynamics.com/v2.0/"
    f"{BC_TENANT_ID}/{BC_ENVIRONMENT}/api/v2.0/companies/{BC_COMPANY_ID}"
)

# Validate required config early (fail-fast)
_required = {
    "BC_TENANT_ID": BC_TENANT_ID,
    "BC_COMPANY_ID": BC_COMPANY_ID,
    "BC_CLIENT_ID": BC_CLIENT_ID,
    "BC_CLIENT_SECRET": BC_CLIENT_SECRET,
}
_missing = [k for k, v in _required.items() if not v]
if _missing:
    raise RuntimeError(
        "Missing required environment variables: " + ", ".join(_missing) + ".\n"
        "Fill them in a local .env (see .env.example) or export them in the environment."
    )


# -----------------------------
#  HELPERS
# -----------------------------
def get_access_token():
    payload = {
        "grant_type": "client_credentials",
        "client_id": BC_CLIENT_ID,
        "client_secret": BC_CLIENT_SECRET,
        "scope": BC_SCOPE,
    }

    res = requests.post(AUTH_URL, data=payload)
    res.raise_for_status()

    return res.json()["access_token"]


def bc_get(url):
    token = get_access_token()
    headers = {"Authorization": f"Bearer {token}"}

    res = requests.get(url, headers=headers)
    res.raise_for_status()

    return res.json()


# -----------------------------
#  MAIN TOOL
# -----------------------------
@mcp.tool()
def get_promised_receipt_date(po_number: str, line_no: int = None) -> dict:
    """
    Retrieve promised receipt date from Business Central for a PO.
    
    Args:
        po_number (str): The external PO number (e.g., "102145")
        line_no (int, optional): Line number. If not supplied, returns all lines.

    Returns:
        Dict containing promised receipt date(s)
    """

    # Fetch PO header first
    po_url = f"{BASE_URL}/purchaseOrders?$filter=number eq '{po_number}'"
    data = bc_get(po_url)

    if len(data.get("value", [])) == 0:
        return {"error": f"PO {po_number} not found."}

    po_id = data["value"][0]["id"]

    # Fetch PO lines
    lines_url = f"{BASE_URL}/purchaseOrders({po_id})/purchaseOrderLines"
    lines_data = bc_get(lines_url)

    lines = lines_data.get("value", [])

    if line_no:
        # Filter for specific line
        filtered = [l for l in lines if l.get("lineNumber") == line_no]

        if not filtered:
            return {"error": f"PO {po_number} line {line_no} not found."}

        line = filtered[0]

        return {
            "po_number": po_number,
            "line_no": line_no,
            "promised_receipt_date": line.get("promisedReceiptDate"),
        }

    # Return all lines
    output = []
    for l in lines:
        output.append(
            {
                "line_no": l.get("lineNumber"),
                "description": l.get("description"),
                "promised_receipt_date": l.get("promisedReceiptDate"),
            }
        )

    return {
        "po_number": po_number,
        "promised_receipt_dates": output,
    }


# -----------------------------
#   RUN MCP SERVER
# -----------------------------
if __name__ == "__main__":
    mcp.run(transport="streamable-http")
