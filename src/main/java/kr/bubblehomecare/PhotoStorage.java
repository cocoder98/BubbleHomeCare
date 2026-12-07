package kr.bubblehomecare;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;
import javax.imageio.ImageIO;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

@Component
class PhotoStorage {
    record Photo(byte[] bytes, String contentType, String digest) {}

    private static final Logger log = LoggerFactory.getLogger(PhotoStorage.class);
    private final Path directory;
    private final int maxCount;
    private final long maxBytes;
    private final Set<String> formats;

    PhotoStorage(@Value("${booking.photos.directory}") Path directory,
                 @Value("${booking.photos.max-per-item}") int maxCount,
                 @Value("${booking.photos.max-bytes}") long maxBytes,
                 @Value("${booking.photos.formats}") String formats) {
        this.directory = directory.toAbsolutePath().normalize();
        this.maxCount = maxCount;
        this.maxBytes = maxBytes;
        this.formats = Arrays.stream(formats.toLowerCase(Locale.ROOT).split(","))
                .map(String::strip).collect(Collectors.toUnmodifiableSet());
    }

    List<Photo> validate(List<MultipartFile> files) {
        if (files.size() > maxCount) {
            throw BookingService.invalid("품목별 사진 개수 제한을 초과했습니다.");
        }
        return files.stream().map(this::validate).toList();
    }

    private Photo validate(MultipartFile file) {
        if (file.isEmpty() || file.getSize() > maxBytes) {
            throw BookingService.invalid("사진 용량을 확인해 주세요.");
        }
        try {
            byte[] bytes = file.getBytes();
            try (var input = ImageIO.createImageInputStream(new ByteArrayInputStream(bytes))) {
                var readers = ImageIO.getImageReaders(input);
                if (!readers.hasNext()) {
                    throw BookingService.invalid("읽을 수 있는 이미지 파일을 첨부해 주세요.");
                }
                var reader = readers.next();
                try {
                    String format = reader.getFormatName().toLowerCase(Locale.ROOT);
                    if (!formats.contains(format)) {
                        throw BookingService.invalid("지원하지 않는 사진 형식입니다.");
                    }
                    reader.setInput(input, true, true);
                    if ((long) reader.getWidth(0) * reader.getHeight(0) > 24_000_000 ||
                            reader.read(0) == null) {
                        throw BookingService.invalid("사진 해상도 또는 파일 내용을 확인해 주세요.");
                    }
                    return new Photo(bytes, "image/" + format, BookingService.sha256(bytes));
                } finally {
                    reader.dispose();
                }
            }
        } catch (IOException e) {
            throw BookingService.invalid("사진 파일을 읽을 수 없습니다.");
        }
    }

    String save(Photo photo, List<Path> createdFiles) throws IOException {
        Files.createDirectories(directory);
        String key = UUID.randomUUID().toString();
        Path path = directory.resolve(key);
        try (var output = Files.newOutputStream(path, StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE)) {
            createdFiles.add(path);
            output.write(photo.bytes());
        }
        return key;
    }

    void cleanUp(List<Path> files) {
        for (Path path : files) {
            try {
                Files.deleteIfExists(path);
            } catch (IOException e) {
                log.error("Could not remove a rolled-back booking photo: {}", path, e);
            }
        }
    }
}
