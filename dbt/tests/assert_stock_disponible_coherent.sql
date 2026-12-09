select *
from {{ ref('fait_stock_jour') }}
where stock_disponible < 0
   or stock_disponible > stock_physique
