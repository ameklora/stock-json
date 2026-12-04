import os
import json
from dotenv import load_dotenv

load_dotenv(".env")

class Config:

    # JSON-словарь {UUID склада МойСклад: название}.
    stores = json.loads(os.environ.get("MS_STORES"))
    print(os.environ.get("MS_STORES"))
    
    #"https://api.moysklad.ru/api/remap/1.2/entity/store/00105633-406e-11ed-0a80-01740002668d",
    #"Питер" : "https://api.moysklad.ru/api/remap/1.2/entity/store/2dbe69ce-cc40-11f0-0a80-0376001ef60e"
    
    contractor_name=os.environ["CONTRACTOR_NAME"]
    contractor_inn=os.environ["CONTRACTOR_INN"]

    price_rrc_id = os.environ["PRICE_RRC_ID"] # Продажа
    price_opt_id = os.environ["PRICE_OPT_ID"] # Дистрибьютор 45

    partner_api_token = os.environ["PARTNER_API_TOKEN"]

    ms_token=os.getenv("MS_API_KEY", "")
    



    
# Брак деколюмп https://api.moysklad.ru/api/remap/1.2/entity/store/c3c82fc4-6b72-11ef-0a80-0c1e000f46d2
# Офис https://api.moysklad.ru/api/remap/1.2/entity/store/dfdcccba-42ae-11ef-0a80-11450041e3bd


"""
https://api.moysklad.ru/api/remap/1.2/report/stock/all?limit=1&filter=store=https://api.moysklad.ru/api/remap/1.2/entity/store/00105633-406e-11ed-0a80-01740002668d&https://api.moysklad.ru/api/remap/1.2/entity/store/2dbe69ce-cc40-11f0-0a80-0376001ef60e

https://api.moysklad.ru/api/remap/1.2/report/stock/bystore/current?filter=assortmentId=12345678-5838-aaeb-0a80-003a003ef439,12345678-279c-aaeb-0a80-00d6001f847c;storeId=12345678-b123-aaee-0a80-012b0001bb10,12345678-b123-aaee-0a80-012b0001bb13" \

product=href
store=href

# Расширенный, не видно складов
https://api.moysklad.ru/api/remap/1.2/report/stock/all?filter=store=https://api.moysklad.ru/api/remap/1.2/entity/store/c3c82fc4-6b72-11ef-0a80-0c1e000f46d2;store=https://api.moysklad.ru/api/remap/1.2/entity/store/dfdcccba-42ae-11ef-0a80-11450041e3bd;product=https://api.moysklad.ru/api/remap/1.2/entity/product/b65a9e53-dbab-11ee-0a80-0203001222c9

# По складам
https://api.moysklad.ru/api/remap/1.2/report/stock/bystore?filter=store=https://api.moysklad.ru/api/remap/1.2/entity/store/c3c82fc4-6b72-11ef-0a80-0c1e000f46d2;store=https://api.moysklad.ru/api/remap/1.2/entity/store/dfdcccba-42ae-11ef-0a80-11450041e3bd;product=https://api.moysklad.ru/api/remap/1.2/entity/product/b65a9e53-dbab-11ee-0a80-0203001222c9

"""
