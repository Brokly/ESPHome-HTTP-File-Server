# ESPHome-HTTP-File-Server (HTTPFS)

A compact HTTP file server and shared storage API for ESP32 running ESPHome. Supports Arduino and ESP-IDF, two embedded web interfaces, and extensible build-time localization.

A compact file server for ESP32 in ESPHome. It allows uploading, downloading, and deleting files through a browser, and also lets other components use Flash as shared storage (for example, NM8036 backups). Files are stored in the root directory; the interface does not provide directory management.

## Installation

Copy the entire `my_components/httpfs` directory into your ESPHome configuration directory. Do not remove `languages`, `web`, or `tools`: they are required by the page generator during the build. Example for a local component:

```yaml
external_components:
  - source:
      type: local
      path: my_components
    components: [httpfs]

esp32:
  board: esp32-s3-devkitc-1
  flash_size: 16MB
  framework:
    type: esp-idf

httpfs:
  id: disk
  disk_kilobytes: 500
  web_style: esphome
  storage_icon: true
  format_button: true
  refresh_interval: 10s
  language: RU
```

Configure `wifi` separately. Choose the Flash size and board according to your hardware. For Arduino, you must explicitly set `filesystem`: `littlefs`, `spiffs`, or `ffat` (`fat` is an alias for `ffat`). For ESP-IDF, only SPIFFS is supported; if `filesystem` is not specified, SPIFFS is selected automatically. `web_server` is optional; HTTPFS uses ESPHome's shared web server infrastructure. Open `http://IP/files` (or `http://IP:PORT/files` if you use a non-default port). Relative URLs are used when the server is accessed through external port forwarding. HTTPFS does not modify `web_server.local` and does not add a link to the main ESPHome interface. A link back to `/` is available on the HTTPFS page.

## YAML parameters

| Parameter | Default | Description |
|---|---|---|
| `id` | automatic | Identifier for access from other components |
| `filesystem` | SPIFFS for ESP-IDF | Arduino: must be `littlefs`, `spiffs`, or `ffat` (`fat` is an alias); ESP-IDF: `spiffs` only |
| `disk_kilobytes` | not set | Partition size in KiB, minimum 4, rounded up to 4096 bytes |
| `web_style` | `small` | `small` = compact; `esphome` = styled like ESPHome |
| `format_button` | `false` | Enable the button and POST `/files/format`; only for an empty or unmounted disk |
| `storage_icon` | `false` | Built-in blue SVG folder icon |
| `refresh_interval` | `10s` | Poll interval for change detection, from `0s` to `1h`; `0s` disables auto-polling |
| `language` | `EN` | Identifier from the language file; case-insensitive |
| `auth` | not set | Custom `username` and `password` when `web_server.auth` is not used |
| `web_auth` | inherited | `false` disables HTTPFS authentication; `true` requires `web_server.auth` |
| `ext_http_report` | `true` | Text details for part of the HTTP errors |

`auth` and `web_auth` are mutually exclusive. Custom HTTPFS credentials cannot be used at the same time as enabled `web_server.auth`.

| HTTPFS setting | Behavior |
|---|---|
| Neither `auth` nor `web_auth` is set | HTTPFS inherits `web_server.auth` if it is configured; otherwise access is unauthenticated |
| `web_auth: true` | Uses `web_server.auth` credentials; this option requires web server authentication to be configured |
| `web_auth: false` | Authentication is disabled for HTTPFS, even if `web_server` has its own credentials |
| `auth` with `username` and `password` | Separate HTTPFS credentials; `web_server.auth` must not be configured, and `web_auth` should not be set |

Example of shared authentication via `web_server`:

```yaml
web_server:
  port: 80
  local: true
  auth:
    username: !secret web_user
    password: !secret web_pass
```

HTTPFS uses HTTP, not HTTPS. Do not expose an unencrypted server directly to the Internet. Even with authentication, HTTP does not encrypt traffic; for remote access, prefer a VPN or a secure reverse proxy.

## Compatibility

| Platform / mode | Support |
|---|---|
| ESP32 | Supported; other platforms are not supported |
| ESP-IDF | SPIFFS only; if `filesystem` is omitted, SPIFFS is selected |
| Arduino | You must explicitly choose `littlefs`, `spiffs`, or `ffat` (`fat` is an alias for `ffat`) |
| Custom `esp32.partitions` CSV | Do not use together with `httpfs.disk_kilobytes`; with a custom partition table, the partition size is defined in the CSV |

The component does not declare a minimum ESPHome version, and the exact validated ESPHome / framework versions are not fixed in the package. When updating ESPHome, first validate the configuration and build for your target board.

## Flash partitions and formatting

Flash size is taken from the ESPHome configuration (`esp32.flash_size`); HTTPFS does not detect it from the physical chip. When `disk_kilobytes` is set, the component registers a partition via `esp32.add_partition`; the automatically created partition is always named `httpfs`, and the subtype depends on the file system: `httpfs,data,spiffs` (0x82), `httpfs,data,fat` (0x81), `httpfs,data,littlefs` (0x83). The same label is passed to the driver through `HTTPFS_PARTITION_LABEL`. For existing SPIFFS devices, the partition layout is not changed. The size is rounded to 4 KiB. Two OTA application partitions are taken into account; the actual application size depends on the final partition table. For 500 KiB, the expected partition size is `0x7D000` (512000 bytes); the usable file system capacity is smaller.

During the build, the final `partitions.csv` and the sizes of the application and storage partitions are reported. If you use your own `esp32.partitions`, do not also set `disk_kilobytes`. Without this parameter, the existing partitions are used; verify compatibility of the partition label and the file system. An older local `partitions.csv` in the component directory is still supported as an additional build file, but its effect must be verified against the final generated partition table.

**Changing the partition table must be verified and flashed over USB.** A normal OTA update does not guarantee that the partition table will be updated. Save your data beforehand. Automatic formatting is not performed on mount failure. Check `storage_ready()`.

To enable formatting through HTTPFS, set `format_button: true`. In both web styles, the button is active only when the disk is empty or unmounted; if files exist or a transfer is in progress, the server rejects the request. When the disk is unmounted, the presence of files is unknown: the dialog warns separately about the risk of data loss. After confirmation, formatting, mounting, and file list refresh are performed. When `false`, the button is absent and POST returns 403.

The direct C++ API `storFormat()` remains an administrative operation without an emptiness check (returns `bool`):

```yaml
button:
  - platform: template
    name: "Format Storage"
    on_press:
      - lambda: |-
          id(disk).storFormat();
```

## Web interface and file operations

Both styles work without CDNs or external resources. The `esphome` style uses suitable ESPHome Web Server v2 elements and visual rules: the `esp-switch` component for the real light/dark theme switch, standard `.btn` and `.rnd` classes for buttons, and `esp-entity-table`-style table borders and alternating rows. The original `esp-switch` implementation is adapted for a standalone page without loading the ESPHome Lit bundle; its state and `state` event match the ESPHome component. Refresh and format actions are represented as momentary `esp-switch` controls: while an operation is in progress, they show `ON` and automatically return to `OFF` after completion or error. Format availability is still determined by the server response. Theme selection is stored in `localStorage` under the `theme` key. In `esphome` style, file selection uses the standard browser file input styled with `.btn`, and the upload starts via a separate `Upload` button, similar to the OTA Update block. Drag-and-drop is accepted across the whole “Files” panel, including the table and the upload button; dropping a file selects it, while the actual transfer starts only after pressing `Upload`. In `small` style, the original behavior is preserved: upload starts immediately after file selection, and delete remains a text action. Both styles support download by name, delete with confirmation, manual refresh, and upload cancelation. Usage and transfer indicators remain native `progress` elements, because ESPHome Web Server v2 has no suitable progress component for these operations. Page and dialog language is controlled by `language`; browser system buttons and low-level server responses may still appear in a different language.

Before upload, the browser requests the file list and free space. Empty files are not supported through the browser. If total capacity is zero, the usage indicator shows 100% with no animation.

### Overwrite

- If there is enough free space, a normal confirmation dialog is shown. The new file is written to temporary `/temp.tmp`; the old file is removed before the final rename.
- If there is enough space only after deleting the old file, a separate warning is shown about irreversible deletion. After confirmation, deletion is performed and free space is checked again.
- If there is not enough space even when the old file is taken into account, a message is shown and the upload does not start.

Declining confirmation does not delete the old file. Capacity checking is preliminary: file system overhead and concurrent operations can still cause a write failure. Normal overwrite is not an atomic transaction: if the final rename fails after the old file has been deleted, the old file may be lost. After agreeing to the pre-delete flow, restoration of the old file is not provided. These dialogs are implemented in the browser and are not server-side restrictions for third-party HTTP clients.

### Transfer speed

The browser sends sequential XHR POST blocks up to 4096 bytes each. The server uses 4096-byte read and write buffers. Progress appears at the beginning of the transfer, is updated from XHR events, and the resulting speed is shown in KiB/s. Cancelation is handled between blocks. The server logs the transfer. Actual speed depends on Wi-Fi quality, Flash fill level, and ESP32 load.

### Automatic refresh

The `revision` counter changes when a modified file is closed, when delete/rename succeeds, and after formatting. Read-only access and normal open without modifications do not require refresh. The browser periodically requests only the revision number; when it changes, it requests JSON data. The server rebuilds the file list cache when needed, provided an upload is not active. Only page data is updated, not the entire page. With `refresh_interval: 0s`, manual refresh and refresh after the page's own operations are still available. The counter is not a lock for file operations.

## Language resources

The package includes `languages/english.txt` and `languages/russian.txt`. All user-facing HTML and JavaScript strings are stored in these files. Adding a language does not require changes to Python, C++, or the YAML schema.

1. Copy `english.txt` to a new `.txt` file in `languages/`.
2. Save it as UTF-8. The first line must be `LANGUAGE=XX` (no spaces before the key). The identifier must be 2–16 characters, start with a Latin letter, and the remaining characters may be Latin letters, digits, or `_`. Case is normalized. The file name itself is arbitrary.
3. Change `NAME` and translate all key values. Do not change the keys. Empty lines and `#` comments are allowed after the first line. Values are single-line; spaces in values are preserved.
4. Specify the identifier in YAML, for example `language: BR`, and build the firmware.

Example fragment (not a complete language file):

```ini
LANGUAGE=RU
NAME=Русский
TITLE=Файловое хранилище
REFRESH=Обновить
CANCEL=Отмена
```

Python automatically discovers all `.txt` files and validates unique codes and keys, completeness, and non-empty translation values. Unknown keys are also treated as an error. English `EN` is mandatory. An error in any language file blocks configuration validation; an unknown selected code is reported together with the list of available languages. Do not use the incomplete example instead of copying a full ready-made file.

During ESPHome configuration validation and build, the component automatically validates language files and generates the embedded pages for the selected language. Users do not need to run generation scripts manually or prepare pages by hand.

Embedded gzip page sizes for the current package (bytes):

| Style | EN | RU |
|---|---:|---:|
| small | 3954 | 4380 |
| small + icon | 4257 | 4681 |
| esphome | 7862 | 8348 |
| esphome + icon | 8143 | 8638 |

## Public C++ API

```cpp
bool storage_ready() const;
bool file_exists(const char *path);
bool file_remove(const char *path);
bool file_rename(const char *from, const char *to);
TrackedFile file_open(const char *path, const char *mode = "r");
std::vector<std::string> file_list();
size_t storage_total_bytes();
size_t storage_used_bytes();
bool storFormat();
```

`TrackedFile` is a movable, non-copyable wrapper around an Arduino or ESP-IDF file object. Use `auto`. Closing the file (including via the destructor) notifies HTTPFS about changes; `flush()` alone does not change the revision. Paths start with `/`. Do not use the reserved name `/temp.tmp`.

### Open modes

| Mode | Purpose |
|---|---|
| `"r"` / `"rb"` | Read an existing file |
| `"w"` / `"wb"` | Write, creating or truncating the file |
| `"a"` / `"ab"` | Append data to the end of the file |

Suffix `b` means binary mode; in ESP-IDF the standard `fopen()` semantics are used.
Do not open important files in `w` mode unless you really intend to overwrite their contents.

### Operations on an open file

| Method | Purpose |
|---|---|
| `file.read()` | Read one byte; `-1` if no data is available or on error |
| `file.read(buffer, length)` | Read up to `length` bytes; returns the actual number of bytes |
| `file.write(buffer, length)` | Write a byte array; returns the number of bytes written |
| `file.seek(offset)` | Set the read/write position from the start of the file; returns `bool` |
| `file.position()` | Get the current position in bytes |
| `file.size()` | Get the file size in bytes |
| `file.available()` | Check whether unread data remains (non-zero value) |
| `file.flush()` | Flush the write buffer |
| `file.close()` | Close the file |
| `if (file)` | Check whether the file was opened successfully |

In ESP-IDF, `seek(offset)` and `position()` are added in `IdfFile`.
For portable code, use **offset from the beginning of the file**.
Extended `seek()` variants with the Arduino `SeekMode` enumeration are not guaranteed here.

### Example: write and read

```cpp
#include "esphome/components/httpfs/httpfs.h"

void write_example(esphome::httpfs::Httpfs *storage) {
  if (!storage || !storage->storage_ready()) return;

  auto file = storage->file_open("/example.bin", "w");
  if (!file) return;

  const uint8_t data[] = {0x10, 0x20, 0x30, 0x40};
  const size_t written = file.write(data, sizeof(data));
  file.flush();
  file.close();

  // written == sizeof(data) means the expected number of bytes was sent.
}

void read_example(esphome::httpfs::Httpfs *storage) {
  if (!storage || !storage->file_exists("/example.bin")) return;

  auto file = storage->file_open("/example.bin", "r");
  if (!file) return;

  const size_t file_size = file.size();
  uint8_t buffer[2]{};
  const size_t first_read = file.read(buffer, sizeof(buffer));
  const size_t current_pos = file.position();

  // Return to the beginning and read two bytes again.
  if (file.seek(0)) {
    const size_t second_read = file.read(buffer, sizeof(buffer));
    (void) second_read;
  }
  file.close();
  (void) file_size;
  (void) first_read;
  (void) current_pos;
}
```

The `storage` pointer must refer to an HTTPFS instance obtained through
ESPHome's `use_id` mechanism in the consumer component. Do not perform file
operations before the file system is mounted (`storage_ready()`).

### Other HTTPFS operations

```cpp
storage->file_exists("/example.bin");
storage->file_rename("/example.bin", "/renamed.bin");
storage->file_remove("/renamed.bin");
auto files = storage->file_list();
size_t total = storage->storage_total_bytes();
size_t used = storage->storage_used_bytes();
```

`file_list()` returns a list of files in the root directory, each with a leading `/`.
SPIFFS does not support true nested directories. Simultaneous writes to the same file
through the HTTP interface and another component are not synchronized.

## HTTP API

| Method | URL | Purpose |
|---|---|---|
| GET | `/files` | Embedded gzip page |
| GET | `/files/rev` | Current revision number |
| GET | `/files/js` | Cached list, capacity, and device name |
| GET | `/files/get/<name>` | Download a file |
| POST | `/files/up` | Upload the next multipart block |
| POST | `/files/del/<name>` | Delete a file |
| POST | `/files/format` | Format storage: 200 success, 403 disabled, 409 disk busy/not empty, 500 error |
| POST | `/files/cancel` | Cancel the current upload |

The JSON contains `device_name`: the device friendly name (`esphome.friendly_name`), or `esphome.name` if no friendly name is configured. This name is displayed in the `esphome` style header, independently of whether the standard `web_server` is configured. No additional YAML options are needed. The JSON additionally contains `ready` (whether the disk is mounted) and, only when `format_button: true`, `format` (whether formatting is allowed). Example JSON: `{"device_name":"Example device","t":"512000","u":"1024","f":[{"n":"/example.bin","s":"4"}]}`. Numbers are transmitted as strings; `t` is total capacity, `u` is used capacity, and `s` is file size, all in bytes. Headers `X-HTTPFS-Revision` and `X-HTTPFS-Refresh` report the cache revision and the refresh interval in milliseconds. File names in URLs are browser-encoded. For multipart upload, the field name is `file`, the first block name is `0/<size>/<name>`, and subsequent blocks use the block number. The protocol is designed for sequential transfer of a single file; parallel uploads are not supported. Third-party clients must check free space and confirm destructive operations on their own.

## Diagnostics

After installation, validate the configuration and build the firmware for your board:

```sh
esphome config your_device.yaml
esphome compile your_device.yaml
```

Open `http://IP/files` and test file listing, upload, download, and deletion with a test file. Before using production storage, make sure the Flash size, file system, and partition table are configured correctly.

If the file system does not mount, check the ESPHome log, the partition label and subtype, and whether the selected file system matches the Flash layout. HTTPFS does not automatically format storage on mount failure. For C++ operations, check `storage_ready()` first.

Do not format production storage or change the partition table without a backup. Verify layout changes on a separate board; when switching to a new partition table, use USB flashing.

## Limitations

ESP32 and Wi-Fi are required. ESP-IDF supports SPIFFS only. The web interface is intended for modern browsers; the original project was tested in Chrome. Concurrent operations from different clients and components are not synchronized; the revision counter is not a mutex replacement. Server diagnostic messages are not fully localized. Manual formatting of an unmounted disk and non-atomic overwrite require extra care when storing important data.
