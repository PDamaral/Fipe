select fuel, price as fuel_price
from {{ source('raw', 'fuel_prices') }}
