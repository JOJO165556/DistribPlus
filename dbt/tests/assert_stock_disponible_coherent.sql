select *
from {{ ref('fait_stock_jour') }}
where stock_physique < 0
   or stock_reserve < 0
   or stock_disponible < 0
   or stock_disponible > stock_physique
