package kr.bubblehomecare;

import jakarta.servlet.http.HttpServletRequest;
import java.time.LocalDateTime;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartHttpServletRequest;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api")
class BookingController {
    record ItemRequest(String serviceCode, Integer quantity) {}
    record BookingRequest(String customerName, String customerPhone, String visitAddress,
                          LocalDateTime preferredVisitAt, String customerNote, List<ItemRequest> items) {}
    record LookupRequest(String receiptNo, String customerPhone) {}
    record ServiceOption(String code, String name, Integer basePrice) {}
    record Item(String serviceCode, String name, int quantity) {}
    record Receipt(String receiptNo, String status, List<Item> items) {}
    record LookupResult(String receiptNo, String status, LocalDateTime preferredVisitAt,
                        LocalDateTime confirmedVisitAt, List<Item> items) {}

    private final BookingService bookings;
    private final int lookupLimit;
    private final Map<String, Integer> lookupCounts = new HashMap<>();
    private long lookupWindow = -1;

    BookingController(BookingService bookings, @Value("${booking.lookup.max-per-minute}") int lookupLimit) {
        this.bookings = bookings;
        this.lookupLimit = lookupLimit;
    }

    @GetMapping("/services")
    List<ServiceOption> services() {
        return bookings.services();
    }

    @PostMapping(value = "/bookings", consumes = "multipart/form-data")
    Receipt book(@RequestHeader("Idempotency-Key") String key,
                 @RequestPart("booking") BookingRequest booking, MultipartHttpServletRequest request) {
        if (request.getParameterMap().keySet().stream().anyMatch(name -> !name.equals("booking"))) {
            throw BookingService.invalid("지원하지 않는 예약 첨부 항목입니다.");
        }
        return bookings.book(key, booking, request.getMultiFileMap());
    }

    @PostMapping("/bookings/lookup")
    LookupResult lookup(@RequestBody LookupRequest lookup, HttpServletRequest request) {
        limitLookup(request.getRemoteAddr());
        return bookings.lookup(lookup);
    }

    @ExceptionHandler(ResponseStatusException.class)
    ResponseEntity<Map<String, String>> bookingError(ResponseStatusException error) {
        String message = error.getReason() == null ? "잠시 뒤 다시 시도해 주세요." : error.getReason();
        return ResponseEntity.status(error.getStatusCode()).body(Map.of("message", message));
    }

    private synchronized void limitLookup(String address) {
        long minute = System.currentTimeMillis() / 60_000;
        if (lookupWindow != minute) {
            lookupCounts.clear();
            lookupWindow = minute;
        }
        if (lookupCounts.getOrDefault(address, 0) >= lookupLimit ||
                (lookupCounts.size() >= 10_000 && !lookupCounts.containsKey(address))) {
            throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS);
        }
        lookupCounts.merge(address, 1, Integer::sum);
    }
}
