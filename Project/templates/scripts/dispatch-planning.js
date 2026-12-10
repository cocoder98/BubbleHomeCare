function dispatchDistance([firstLatitude, firstLongitude], [secondLatitude, secondLongitude]) {
    const radians = degrees => degrees * Math.PI / 180;
    const latitude = Math.sin(radians(secondLatitude - firstLatitude) / 2);
    const longitude = Math.sin(radians(secondLongitude - firstLongitude) / 2);
    const haversine = latitude ** 2 + Math.cos(radians(firstLatitude)) * Math.cos(radians(secondLatitude)) * longitude ** 2;
    return 6371 * 2 * Math.asin(Math.sqrt(Math.min(1, haversine)));
}

function planDispatchByDistance(bookings, people) {
    if (bookings.length > 15) throw new Error('직선거리 계산은 한 번에 최대 15건까지 가능합니다.');
    bookings = [...bookings].sort((a, b) => a.time.localeCompare(b.time) || a.id.localeCompare(b.id));
    const coordinates = bookings.map(dispatchCoordinates);
    if (coordinates.some(location => !location)) throw new Error('선택한 예약 중 지도 좌표가 없는 방문지가 있습니다.');

    const distance = coordinates.map(origin => coordinates.map(destination => dispatchDistance(origin, destination)));
    const maskCount = 1 << bookings.length;
    const shortestSize = Math.floor(bookings.length / people);
    const longestSize = Math.ceil(bookings.length / people);
    const stops = new Uint8Array(maskCount);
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
            routeCosts[mask] = bookings[first].time === bookings[next].time
                ? Infinity : distance[first][next] + routeCosts[rest];
        }
        if (stops[mask] < shortestSize || stops[mask] > longestSize || !Number.isFinite(routeCosts[mask])) continue;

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
    const impossible = {clusterCost: Infinity, distanceKm: Infinity};
    function partition(remaining, groups) {
        if (!groups) return remaining ? impossible : {clusterCost: 0, distanceKm: 0};
        if (stops[remaining] < groups * shortestSize || stops[remaining] > groups * longestSize) return impossible;
        if (memo[groups].has(remaining)) return memo[groups].get(remaining);
        const first = remaining & -remaining;
        const rest = remaining ^ first;
        let best = impossible;
        for (let subset = rest; ; subset = (subset - 1) & rest) {
            const route = subset | first;
            if (stops[route] >= shortestSize && stops[route] <= longestSize && Number.isFinite(routeCosts[route])) {
                const next = partition(remaining ^ route, groups - 1);
                const clusterCost = clusterCosts[route] + next.clusterCost;
                const distanceKm = routeCosts[route] + next.distanceKm;
                if (clusterCost < best.clusterCost
                    || (clusterCost === best.clusterCost && distanceKm < best.distanceKm)) {
                    best = {clusterCost, distanceKm, route};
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
        throw new Error('같은 시간에 방문하는 예약을 각자 맡을 수 있도록 인원수를 늘리거나 예약 선택을 조정해 주세요.');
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
