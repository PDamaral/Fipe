-- A Peer Benchmark exists exactly when there is at least one peer.
select plate, peers, total_cost_peer_average
from {{ ref('mart_vehicle_peer_benchmark') }}
where (peers = 0) <> (total_cost_peer_average is null)
