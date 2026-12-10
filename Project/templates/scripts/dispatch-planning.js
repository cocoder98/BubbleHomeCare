function dispatchDistance([firstLatitude, firstLongitude], [secondLatitude, secondLongitude]) {
    const radians = degrees => degrees * Math.PI / 180;
    const latitude = Math.sin(radians(secondLatitude - firstLatitude) / 2);
    const longitude = Math.sin(radians(secondLongitude - firstLongitude) / 2);
    const haversine = latitude ** 2 + Math.cos(radians(firstLatitude)) * Math.cos(radians(secondLatitude)) * longitude ** 2;
    return 6371 * 2 * Math.asin(Math.sqrt(Math.min(1, haversine)));
}

function planDispatchByDistance(bookings, people) {
    if (bookings.length > maxDispatchRouteStops) {
        throw new Error(`직선거리 계산은 한 번에 최대 ${maxDispatchRouteStops}건까지 가능합니다.`);
    }
    bookings = [...bookings].sort((a, b) => a.time.localeCompare(b.time) || a.id.localeCompare(b.id));
    const coordinates = bookings.map(booking => booking.coordinates);
    if (coordinates.some(location => !location)) throw new Error('선택한 예약 중 지도 좌표가 없는 방문지가 있습니다.');

    const distance = coordinates.map(origin => coordinates.map(destination => dispatchDistance(origin, destination)));
    const maskCount = 1 << bookings.length;
    const shortestSize = Math.floor(bookings.length / people);
    const longestSize = Math.ceil(bookings.length / people);
    const stops = new Uint8Array(maskCount);
    const overlappingStops = new Uint8Array(maskCount);
    const routeCosts = new Float64Array(maskCount);
    const clusterCosts = new Float64Array(maskCount);
    const firstStops = new Uint8Array(maskCount);
    for (let mask = 1; mask < maskCount; mask++) {
        const firstBit = mask & -mask;
        const rest = mask ^ firstBit;
        const first = 31 - Math.clz32(firstBit);
        firstStops[mask] = first;
        stops[mask] = stops[rest] + 1;
        if (rest) {
            const next = firstStops[rest];
            overlappingStops[mask] = overlappingStops[rest] + Number(bookings[first].time === bookings[next].time);
            routeCosts[mask] = distance[first][next] + routeCosts[rest];
        }
        if (stops[mask] < shortestSize || stops[mask] > longestSize) continue;

        // The medoid is the visit with the smallest total distance to the group.
        let bestCluster = Infinity;
        for (let centers = mask; centers; centers &= centers - 1) {
            const center = 31 - Math.clz32(centers & -centers);
            let cost = 0;
            for (let members = mask; members; members &= members - 1) {
                cost += distance[center][31 - Math.clz32(members & -members)];
            }
            bestCluster = Math.min(bestCluster, cost);
        }
        clusterCosts[mask] = bestCluster;
    }

    // Each route follows the booked time order. Requiring the first remaining
    // stop in the next group avoids evaluating the same partition in each order.
    const memo = Array.from({length: people + 1}, () => new Map());
    const impossible = {overlapCount: Infinity, clusterCost: Infinity, distanceKm: Infinity};
    function partition(remaining, groups) {
        if (!groups) return remaining ? impossible : {overlapCount: 0, clusterCost: 0, distanceKm: 0};
        if (stops[remaining] < groups * shortestSize || stops[remaining] > groups * longestSize) return impossible;
        if (memo[groups].has(remaining)) return memo[groups].get(remaining);
        const first = remaining & -remaining;
        const rest = remaining ^ first;
        let best = impossible;
        for (let subset = rest; ; subset = (subset - 1) & rest) {
            const route = subset | first;
            if (stops[route] >= shortestSize && stops[route] <= longestSize) {
                const next = partition(remaining ^ route, groups - 1);
                const overlapCount = overlappingStops[route] + next.overlapCount;
                const clusterCost = clusterCosts[route] + next.clusterCost;
                const distanceKm = routeCosts[route] + next.distanceKm;
                if (overlapCount < best.overlapCount || (overlapCount === best.overlapCount
                    && (clusterCost < best.clusterCost || (clusterCost === best.clusterCost && distanceKm < best.distanceKm)))) {
                    best = {overlapCount, clusterCost, distanceKm, route};
                }
            }
            if (subset === 0) break;
        }
        memo[groups].set(remaining, best);
        return best;
    }

    let remaining = maskCount - 1;
    const best = partition(remaining, people);
    if (!Number.isFinite(best.clusterCost)) {
        throw new Error('경로를 나눌 수 없습니다. 예약과 팀 선택을 확인해 주세요.');
    }
    const routes = [];
    for (let groups = people; groups > 0; groups--) {
        const {route} = memo[groups].get(remaining);
        const reservations = bookings.filter((booking, index) => route & (1 << index)).map(booking => booking.id);
        routes.push({reservations, distanceKm: routeCosts[route]});
        remaining ^= route;
    }
    return {routes, totalDistanceKm: best.distanceKm};
}
const maxDispatchRouteStops = 15;


function shortestTeamVisitOrder(bookings) {
    const size = bookings.length;
    if (size < 2) return bookings;
    if (size > maxDispatchRouteStops) throw new Error(`팀당 최대 ${maxDispatchRouteStops}건까지 계산할 수 있습니다.`);
    if (bookings.some(booking => !booking.coordinates)) throw new Error('지도 좌표가 없는 방문지가 있습니다.');

    const distances = bookings.map(origin => bookings.map(destination =>
        dispatchDistance(origin.coordinates, destination.coordinates)));
    const fullMask = (1 << size) - 1;
    const costs = new Float64Array((fullMask + 1) * size).fill(Infinity);
    const previous = new Int8Array(costs.length).fill(-1);
    for (let stop = 0; stop < size; stop++) costs[(1 << stop) * size + stop] = 0;

    for (let visited = 1; visited <= fullMask; visited++) {
        for (let ends = visited; ends; ends &= ends - 1) {
            const last = 31 - Math.clz32(ends & -ends);
            const cost = costs[visited * size + last];
            for (let remaining = fullMask ^ visited; remaining; remaining &= remaining - 1) {
                const nextBit = remaining & -remaining;
                const next = 31 - Math.clz32(nextBit);
                const index = (visited | nextBit) * size + next;
                const nextCost = cost + distances[last][next];
                if (nextCost < costs[index]) {
                    costs[index] = nextCost;
                    previous[index] = last;
                }
            }
        }
    }

    let last = 0;
    for (let stop = 1; stop < size; stop++) {
        if (costs[fullMask * size + stop] < costs[fullMask * size + last]) last = stop;
    }
    const currentCost = bookings.slice(1).reduce((sum, _, index) => sum + distances[index][index + 1], 0);
    if (currentCost <= costs[fullMask * size + last] + 1e-9) return bookings;

    const order = [];
    for (let visited = fullMask; visited; ) {
        order.unshift(last);
        const predecessor = previous[visited * size + last];
        visited ^= 1 << last;
        last = predecessor;
    }
    // A route and its reverse have the same distance. Prefer the earlier stop in the current order.
    if (order[0] > order.at(-1)) order.reverse();
    return order.map(index => bookings[index]);
}
