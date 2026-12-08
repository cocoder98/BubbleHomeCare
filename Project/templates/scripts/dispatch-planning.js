function dispatchDistance([firstLatitude, firstLongitude], [secondLatitude, secondLongitude]) {
    const radians = degrees => degrees * Math.PI / 180;
    const latitude = Math.sin(radians(secondLatitude - firstLatitude) / 2);
    const longitude = Math.sin(radians(secondLongitude - firstLongitude) / 2);
    const haversine = latitude ** 2 + Math.cos(radians(firstLatitude)) * Math.cos(radians(secondLatitude)) * longitude ** 2;
    return 6371 * 2 * Math.asin(Math.sqrt(Math.min(1, haversine)));
}

function planDispatchByDistance(bookings, people) {
    if (bookings.length > 15) throw new Error('직선거리 계산은 한 번에 최대 15건까지 가능합니다.');
    const coordinates = bookings.map(dispatchCoordinates);
    if (coordinates.some(location => !location)) throw new Error('선택한 예약 중 지도 좌표가 없는 방문지가 있습니다.');

    const distance = coordinates.map(origin => coordinates.map(destination => dispatchDistance(origin, destination)));
    const maskCount = 1 << bookings.length;
    const shortestSize = Math.floor(bookings.length / people);
    const longestSize = Math.ceil(bookings.length / people);
    const stops = new Uint8Array(maskCount);
    const routeCosts = new Float64Array(maskCount);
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
    }

    // Each route follows the booked time order. Requiring the first remaining
    // stop in the next group avoids evaluating the same partition in each order.
    const memo = Array.from({length: people + 1}, () => new Map());
    function partition(remaining, groups) {
        if (!groups) return remaining ? Infinity : 0;
        if (stops[remaining] < groups * shortestSize || stops[remaining] > groups * longestSize) return Infinity;
        if (memo[groups].has(remaining)) return memo[groups].get(remaining).cost;
        const first = remaining & -remaining;
        const rest = remaining ^ first;
        let best = {cost: Infinity, route: 0};
        for (let subset = rest; ; subset = (subset - 1) & rest) {
            const route = subset | first;
            if (stops[route] >= shortestSize && stops[route] <= longestSize && Number.isFinite(routeCosts[route])) {
                const cost = routeCosts[route] + partition(remaining ^ route, groups - 1);
                if (cost < best.cost) best = {cost, route};
            }
            if (subset === 0) break;
        }
        memo[groups].set(remaining, best);
        return best.cost;
    }

    let remaining = maskCount - 1;
    if (!Number.isFinite(partition(remaining, people))) {
        throw new Error('같은 시간에 방문하는 예약을 각자 맡을 수 있도록 인원수를 늘리거나 예약 선택을 조정해 주세요.');
    }
    const routes = [];
    for (let groups = people; groups > 0; groups--) {
        const {route} = memo[groups].get(remaining);
        const reservations = bookings.filter((booking, index) => route & (1 << index)).map(booking => booking.id);
        routes.push({reservations, distanceKm: routeCosts[route]});
        remaining ^= route;
    }
    return {routes, unassigned: []};
}
