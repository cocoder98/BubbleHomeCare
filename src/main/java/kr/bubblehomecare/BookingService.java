package kr.bubblehomecare;

import static kr.bubblehomecare.BookingController.*;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.Statement;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.*;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.util.MultiValueMap;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

@Service
class BookingService {
    private record Stored(long id, String receiptNo, String status, String fingerprint,
                          LocalDateTime preferred, LocalDateTime confirmed) {}

    private static final String BOOKING_COLUMNS =
            "id, receipt_no, status, request_fingerprint, preferred_visit_at, confirmed_visit_at";
    private static final String RECEIVED = "RECEIVED";
    private final JdbcTemplate db;
    private final TransactionTemplate transaction;
    private final ObjectMapper json;
    private final PhotoStorage storage;

    BookingService(JdbcTemplate db, PlatformTransactionManager manager, ObjectMapper json, PhotoStorage storage) {
        this.db = db;
        this.transaction = new TransactionTemplate(manager);
        this.json = json;
        this.storage = storage;
    }

    List<ServiceOption> services() {
        return db.query("SELECT code,name,base_price FROM services WHERE is_active=TRUE ORDER BY id",
                (r, i) -> new ServiceOption(r.getString("code"), r.getString("name"),
                        r.getObject("base_price", Integer.class)));
    }

    Receipt book(String key, BookingRequest input, MultiValueMap<String, MultipartFile> files) {
        if (!key.matches("[A-Za-z0-9_-]{1,64}")) {
            throw invalid("요청 키 형식이 올바르지 않습니다.");
        }
        BookingRequest booking = normalize(input);
        Map<String, List<PhotoStorage.Photo>> photos = new TreeMap<>();
        for (String part : files.keySet()) {
            if (part.equals("booking")) {
                continue;
            }
            if (!part.startsWith("photos.") ||
                    booking.items().stream().noneMatch(item -> part.equals("photos." + item.serviceCode()))) {
                throw invalid("선택한 품목에만 사진을 첨부할 수 있습니다.");
            }
            photos.put(part.substring("photos.".length()), storage.validate(files.get(part)));
        }
        String fingerprint = fingerprint(booking, photos);
        Optional<Stored> existing = findByKey(key);
        if (existing.isPresent()) {
            return replay(existing.get(), fingerprint);
        }
        try {
            return transaction.execute(status -> insert(booking, key, fingerprint, photos));
        } catch (DuplicateKeyException e) {
            return replay(findByKey(key).orElseThrow(() -> e), fingerprint);
        }
    }

    private Receipt insert(BookingRequest booking, String key, String fingerprint,
                           Map<String, List<PhotoStorage.Photo>> photos) {
        String receiptNo = "BHC-" + UUID.randomUUID().toString().replace("-", "").toUpperCase(Locale.ROOT);
        LocalDateTime now = LocalDateTime.now(ZoneOffset.UTC).withNano(0);
        List<Path> createdFiles = new ArrayList<>();
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCompletion(int status) {
                if (status == STATUS_ROLLED_BACK) {
                    storage.cleanUp(createdFiles);
                } else if (status == STATUS_UNKNOWN && !createdFiles.isEmpty()) {
                    reconcileFiles(key, receiptNo, createdFiles);
                }
            }
        });
        long bookingId = insertId("""
                INSERT INTO bookings (receipt_no,customer_name,customer_phone,visit_address,
                  preferred_visit_at,customer_note,status,created_at,idempotency_key,request_fingerprint)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                """, receiptNo, booking.customerName(), booking.customerPhone(), booking.visitAddress(),
                booking.preferredVisitAt(), booking.customerNote(), RECEIVED, now, key, fingerprint);
        for (ItemRequest item : booking.items()) {
            var serviceIds = db.queryForList("SELECT id FROM services WHERE code=? AND is_active=TRUE FOR SHARE",
                    Long.class, item.serviceCode());
            if (serviceIds.isEmpty()) {
                throw invalid("신청할 수 없는 서비스입니다.");
            }
            long itemId = insertId("INSERT INTO booking_items (booking_id,service_id,quantity) VALUES (?,?,?)",
                    bookingId, serviceIds.get(0), item.quantity());
            for (PhotoStorage.Photo photo : photos.getOrDefault(item.serviceCode(), List.of())) {
                try {
                    String storageKey = storage.save(photo, createdFiles);
                    db.update("""
                            INSERT INTO booking_item_photos
                              (booking_item_id,storage_key,content_type,file_size_bytes,created_at)
                            VALUES (?,?,?,?,?)
                            """, itemId, storageKey, photo.contentType(), photo.bytes().length, now);
                } catch (IOException e) {
                    throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "사진 저장에 실패했습니다.", e);
                }
            }
        }
        db.update("INSERT INTO booking_status_history (booking_id,new_status,changed_at) VALUES (?,?,?)",
                bookingId, RECEIVED, now);
        return new Receipt(receiptNo, RECEIVED, items(bookingId));
    }

    private void reconcileFiles(String key, String receiptNo, List<Path> files) {
        var independent = new TransactionTemplate(Objects.requireNonNull(transaction.getTransactionManager()));
        independent.setPropagationBehavior(org.springframework.transaction.TransactionDefinition.PROPAGATION_REQUIRES_NEW);
        boolean committed = Boolean.TRUE.equals(independent.execute(status ->
                findByKey(key).filter(booking -> booking.receiptNo().equals(receiptNo)).isPresent()));
        if (!committed) {
            storage.cleanUp(files);
        }
    }

    LookupResult lookup(LookupRequest request) {
        String receipt = request.receiptNo() == null ? "" : request.receiptNo().strip().toUpperCase(Locale.ROOT);
        String phone = phone(request.customerPhone());
        if (!receipt.matches("BHC-[A-F0-9]{32}") || !phone.matches("[0-9]{9,15}")) {
            throw notFound();
        }
        Stored booking = find("receipt_no=? AND customer_phone=?", receipt, phone).orElseThrow(BookingService::notFound);
        return new LookupResult(booking.receiptNo(), booking.status(), booking.preferred(), booking.confirmed(),
                items(booking.id()));
    }

    private Optional<Stored> findByKey(String key) {
        return find("idempotency_key=?", key);
    }

    private Optional<Stored> find(String condition, Object... values) {
        return db.query("SELECT " + BOOKING_COLUMNS + " FROM bookings WHERE " + condition,
                (r, i) -> new Stored(r.getLong("id"), r.getString("receipt_no"), r.getString("status"),
                        r.getString("request_fingerprint"), r.getObject("preferred_visit_at", LocalDateTime.class),
                        r.getObject("confirmed_visit_at", LocalDateTime.class)), values).stream().findFirst();
    }

    private Receipt replay(Stored booking, String fingerprint) {
        if (!booking.fingerprint().equals(fingerprint)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "같은 요청 키에 다른 내용이 제출되었습니다.");
        }
        return new Receipt(booking.receiptNo(), booking.status(), items(booking.id()));
    }

    private List<Item> items(long id) {
        return db.query("""
                SELECT s.code,s.name,i.quantity FROM booking_items i JOIN services s ON s.id=i.service_id
                WHERE i.booking_id=? ORDER BY i.id
                """, (r, i) -> new Item(r.getString("code"), r.getString("name"), r.getInt("quantity")), id);
    }

    private long insertId(String sql, Object... values) {
        var key = new GeneratedKeyHolder();
        db.update(connection -> {
            var statement = connection.prepareStatement(sql, Statement.RETURN_GENERATED_KEYS);
            for (int i = 0; i < values.length; i++) {
                statement.setObject(i + 1, values[i]);
            }
            return statement;
        }, key);
        return Objects.requireNonNull(key.getKey()).longValue();
    }

    private static BookingRequest normalize(BookingRequest request) {
        String name = required(request.customerName(), 100, "고객명");
        String address = required(request.visitAddress(), 300, "작업 주소");
        String phone = phone(request.customerPhone());
        LocalDateTime preferred = request.preferredVisitAt();
        String note = request.customerNote() == null ? "" : request.customerNote().strip();
        if (!phone.matches("[0-9]{9,15}") || preferred == null || preferred.getYear() < 1000 ||
                preferred.getYear() > 9999 || preferred.getNano() != 0 || note.length() > 4000) {
            throw invalid("휴대폰 번호, 희망 일시 또는 요청사항을 확인해 주세요.");
        }
        if (request.items() == null || request.items().isEmpty()) {
            throw invalid("서비스를 하나 이상 선택해 주세요.");
        }
        Map<String, ItemRequest> items = new TreeMap<>();
        for (ItemRequest item : request.items()) {
            if (item == null || item.serviceCode() == null || !item.serviceCode().matches("[A-Z0-9_]{1,40}") ||
                    item.quantity() == null || item.quantity() < 1 || items.putIfAbsent(item.serviceCode(), item) != null) {
                throw invalid("서비스 코드, 중복 선택 또는 수량을 확인해 주세요.");
            }
        }
        return new BookingRequest(name, phone, address, preferred, note.isEmpty() ? null : note,
                List.copyOf(items.values()));
    }

    private String fingerprint(BookingRequest booking, Map<String, List<PhotoStorage.Photo>> photos) {
        Map<String, List<String>> digests = new TreeMap<>();
        photos.forEach((code, list) -> digests.put(code, list.stream().map(PhotoStorage.Photo::digest).sorted().toList()));
        try {
            return sha256(json.writeValueAsBytes(List.of(booking, digests)));
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String required(String value, int length, String field) {
        String normalized = value == null ? "" : value.strip();
        if (normalized.isEmpty() || normalized.length() > length) {
            throw invalid(field + "을 확인해 주세요.");
        }
        return normalized;
    }

    private static String phone(String value) {
        return value == null ? "" : value.replaceAll("(?U)[\\s-]", "");
    }

    static ResponseStatusException invalid(String message) {
        return new ResponseStatusException(HttpStatus.BAD_REQUEST, message);
    }

    private static ResponseStatusException notFound() {
        return new ResponseStatusException(HttpStatus.NOT_FOUND, "일치하는 예약이 없습니다.");
    }
}
