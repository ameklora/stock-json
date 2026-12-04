from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pathlib import Path
from fastapi.exceptions import HTTPException
from app.auth import verify_partner_token

router = APIRouter()

STOCK_FILE = Path("temp/stock.json")


@router.get("/stock", dependencies=[Depends(verify_partner_token)])
def get_stock():
    if not STOCK_FILE.is_file():
        raise HTTPException(
            status_code=404,
            detail="Файл остатков ещё не сформирован"
        )
    return FileResponse(
        path=STOCK_FILE,
        media_type="application/json; charset=utf-8"
    )
    

    
