from .localization import read_languages, generate
from pathlib import Path
from functools import wraps
import csv
import io
import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import esp32, web_server_base
from esphome.components.esp32 import (
    add_extra_build_file, 
    add_idf_component, 
    include_builtin_idf_component, 
    require_vfs_dir,
    add_idf_sdkconfig_option,
    get_esp32_variant,
    require_fatfs,
)
from esphome.components.esp32.const import (
    KEY_ESP32,
    KEY_FLASH_SIZE,
)
from esphome.components.web_server_base import CONF_WEB_SERVER_BASE_ID
from esphome.core import CORE

from esphome.const import (
   CONF_ID,
   CONF_AUTH,
   CONF_PASSWORD,
   CONF_USERNAME,
   CONF_WEB_SERVER,
   PLATFORM_ESP32,
)
import esphome.final_validate as fv
from esphome.types import ConfigType

PARTITIONS_USER_FILENAME = "partitions.csv"
CONF_DISK_SIZE = "disk_kilobytes"
CONF_WEB_AUTH = "web_auth"
CONF_HTTP_REPORT = "ext_http_report"
CONF_FILE_SYSTEM ="filesystem"
CONF_LITTLEFS = "LITTLEFS"
CONF_SPIFFS = "SPIFFS"
CONF_FFAT = "FFAT"
CONF_2M = "2MB"
CONF_4M = "4MB"
CONF_8M = "8MB"
CONF_16M = "16MB"
CONF_32M = "32MB"

def AUTO_LOAD() -> list[str]:
    auto_load = ["web_server_base", "ota.web_server"]
    return auto_load

CODEOWNERS = ["@Brokly"]
DEPENDENCIES = ["wifi"]

OPTIONS_FS = {
    CONF_LITTLEFS: 0,
    CONF_SPIFFS: 1,
    CONF_FFAT: 2,
    "FAT": 2,  # YAML alias for the existing FFat driver
}

# HTTPFS uses one stable label; the subtype identifies the filesystem.
# Keep the deployed SPIFFS label and use it for new automatic layouts.
FS_PARTITIONS = {
    CONF_SPIFFS: ("httpfs", "spiffs"),
    CONF_FFAT: ("httpfs", "fat"),
    CONF_LITTLEFS: ("httpfs", "littlefs"),
}

def filesystem_partition(config):
    for filesystem, partition in FS_PARTITIONS.items():
        if fs_is(config, filesystem):
            return partition
    raise cv.Invalid("Unknown HTTPFS filesystem")

httpfs_ns = cg.esphome_ns.namespace("httpfs")
Httpfs = httpfs_ns.class_("Httpfs", cg.Component)

def validate_auth(config):
    if CONF_AUTH in config and CONF_WEB_AUTH in config:
       raise cv.Invalid( 
            f"You only need to use one parameter '{CONF_WEB_AUTH}' or '{CONF_AUTH}'\n"
            f" Use one of the three:\n"
            f" 1. Do not use credentials to open file server pages: '{CONF_WEB_AUTH}: False'.\n"
            f" 2. Use credentials from the web server '{CONF_WEB_AUTH}: True' or the absence of any parameters.\n"
            f" 3. Use alternative credentials (only if authorization is disabled on the web server):\n"
            f"      {CONF_AUTH}:\n"
            f"        {CONF_USERNAME}: 'your username'\n"
            f"        {CONF_PASSWORD}: 'your pasword'"
       )
    return config

def is_idf_framework():
    """Detect framework from the validated ESP32 configuration."""
    framework = (CORE.config or {}).get("esp32", {}).get("framework", {})
    return framework.get("type") == "esp-idf"

def fs_is(config, name):
    """Accept both the enum value and its YAML spelling."""
    value = config[CONF_FILE_SYSTEM]
    return value == OPTIONS_FS[name] or (isinstance(value, str) and OPTIONS_FS.get(value.upper()) == OPTIONS_FS[name])

def validate_fs(config):
    require_vfs_dir()
    # На этапе CONFIG_SCHEMA CORE.config может ещё не содержать esp32.framework.
    # Выбор значения по умолчанию переносим в FINAL_VALIDATE_SCHEMA.
    if CONF_FILE_SYSTEM in config and fs_is(config, CONF_FFAT):
       require_fatfs()
    return config

def install_partition_report():
    # The ESP32 writer invokes copy_files after all codegen jobs have run.
    # Read its actual output; no partition calculation or CSV changes here.
    original = esp32.copy_files
    if getattr(original, "_httpfs_report", False):
        return

    @wraps(original)
    def report(*args, **kwargs):
        result = original(*args, **kwargs)
        path = Path(CORE.relative_build_path("partitions.csv"))
        if not path.is_file():
            print(f"HTTPFS: partition CSV not found: {path}", flush=True)
            return result
        content = path.read_text(encoding="utf-8-sig")
        print(f"\nHTTPFS: final partition table ({path}):\n{content}", flush=True)
        def size_bytes(value):
            value = value.strip().upper()
            if value.endswith("K"):
                return int(value[:-1], 0) * 1024
            if value.endswith("M"):
                return int(value[:-1], 0) * 1024 * 1024
            return int(value, 0)
        for row in csv.reader(io.StringIO(content), skipinitialspace=True):
            if len(row) >= 5 and not row[0].lstrip().startswith("#"):
                if row[1].strip() == "app" or row[0].strip() in ("httpfs", "spiffs", "ffat", "fat", "littlefs") or (row[1].strip().lower() in ("data", "0x01", "0x1", "1") and row[2].strip().lower() in ("spiffs", "fat", "littlefs", "0x81", "0x82", "0x83", "129", "130", "131")):
                    try:
                        print(f"  {row[0].strip()}: {size_bytes(row[4])} bytes", flush=True)
                    except ValueError:
                        pass
        return result

    report._httpfs_report = True
    esp32.copy_files = report

def validate_language(value):
    code = cv.string_strict(value).strip().upper()
    try:
        languages = read_languages()
    except (ValueError, OSError) as exc:
        raise cv.Invalid(str(exc)) from exc
    if code not in languages:
        raise cv.Invalid(f"Unknown HTTPFS language {code}; available: {', '.join(languages)}")
    return code

CONFIG_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(Httpfs),
            cv.GenerateID(CONF_WEB_SERVER_BASE_ID): cv.use_id(
                web_server_base.WebServerBase
            ),
            cv.Optional(CONF_FILE_SYSTEM): cv.enum(OPTIONS_FS, upper=True),
            cv.Optional(CONF_DISK_SIZE): cv.All(cv.uint32_t, cv.Range(min=4)),
            cv.Optional(CONF_WEB_AUTH): cv.boolean,
            cv.Optional(CONF_HTTP_REPORT, default = True): cv.boolean,
            cv.Optional("language", default="EN"): validate_language,
            cv.Optional("storage_icon", default=False): cv.boolean,
            cv.Optional("format_button", default=False): cv.boolean,
            cv.Optional("web_style", default="small"): cv.one_of("small", "esphome", lower=True),
            cv.Optional("refresh_interval", default="10s"): cv.All(cv.time_period_microseconds, lambda v: v if 0 <= v.total_milliseconds <= 3600000 else (_ for _ in ()).throw(cv.Invalid("refresh_interval must be 0s..1h"))),
            cv.Optional(CONF_AUTH): cv.Schema(
                {
                    cv.Required(CONF_USERNAME): cv.All(
                        cv.string_strict, cv.Length(min=1)
                    ),
                    cv.Required(CONF_PASSWORD): cv.All(
                        cv.string_strict, cv.Length(min=1)
                    ),
                }
            ),
        }
    ).extend(cv.COMPONENT_SCHEMA),
    cv.only_on(
        [
            PLATFORM_ESP32,
        ]
    ),
    validate_fs,
    validate_auth,
)

def _final_validate(config: ConfigType) -> ConfigType:
    full_config = fv.full_config.get()
    wifi_conf = full_config.get("wifi")
    if wifi_conf is None:
        raise cv.Invalid(f"HTTP file server requires the wifi component to be configured")
    
    # Здесь доступна полная конфигурация, включая выбранный фреймворк.
    framework = full_config.get("esp32", {}).get("framework", {}).get("type")
    if CONF_FILE_SYSTEM not in config:
        if framework == "esp-idf":
            config[CONF_FILE_SYSTEM] = OPTIONS_FS[CONF_SPIFFS]
        else:
            raise cv.Invalid("Arduino requires an explicit httpfs.filesystem setting (littlefs, spiffs, or ffat)")
    if framework == "esp-idf" and not fs_is(config, CONF_SPIFFS):
        raise cv.Invalid("ESP-IDF supports SPIFFS only")

    if CONF_DISK_SIZE in config:
        esp_conf = full_config["esp32"]
        if isinstance(esp_conf.get(esp32.CONF_PARTITIONS), str):
            raise cv.Invalid("httpfs.disk_kilobytes cannot be combined with esp32.partitions CSV; omit disk_kilobytes to use the CSV")
        flash = int(str(CORE.data[KEY_ESP32][KEY_FLASH_SIZE]).removesuffix("MB")) * 1024 * 1024
        size = (int(config[CONF_DISK_SIZE]) * 1024 + 4095) & ~4095
        if size + 0x80000 + 2 * 0x80000 > flash:
            raise cv.Invalid("HTTPFS disk is too large for configured flash and two 512 KiB OTA apps")

    web_conf = full_config.get("web_server")
    web_auth = web_conf.get("auth") if web_conf is not None else None

    # Авторизация веб-сервера может быть Basic или Digest. Проверку выполняет
    # сам ESPHome; HTTPFS передаёт ему те же учётные данные.
    if config.get(CONF_WEB_AUTH) is True and web_auth is None:
        raise cv.Invalid("httpfs.web_auth: true requires web_server.auth to be configured")
    if CONF_AUTH in config and web_auth is not None and config.get(CONF_WEB_AUTH, True):
        raise cv.Invalid("httpfs.auth cannot be used together with web_server.auth; set httpfs.web_auth: false to disable web server authentication for HTTPFS")

    return config

FINAL_VALIDATE_SCHEMA = _final_validate

async def to_code(config):

    install_partition_report()
    paren = await cg.get_variable(config[CONF_WEB_SERVER_BASE_ID])
    var = cg.new_Pvariable(config[CONF_ID], paren)
    await cg.register_component(var, config)
    cg.add_define("HTTPFS_REFRESH_MS", int(config["refresh_interval"].total_milliseconds))
    page = config["web_style"].upper() + ("_ICON" if config["storage_icon"] else "")
    cg.add_define("HTTPFS_PAGE_" + page)
    if config["format_button"]:
        cg.add_define("HTTPFS_FORMAT_BUTTON")
    generate()
    cg.add_define("HTTPFS_LANG_" + config["language"])
    if is_idf_framework():
        cg.add_define("HTTPFS_USE_ESP_IDF")
        include_builtin_idf_component("spiffs")
    else:
        cg.add_library("FS", None)

    if CONF_DISK_SIZE in config:
        size = (int(config[CONF_DISK_SIZE]) * 1024 + 4095) & ~4095
        label, subtype = filesystem_partition(config)
        esp32.add_partition(label, "data", subtype, size)
        cg.add_define("HTTPFS_PARTITION_LABEL", cg.RawExpression(f'"{label}"'))
        print(f"HTTPFS: flash={CORE.data[KEY_ESP32][KEY_FLASH_SIZE]}, partition={label}, subtype={subtype}, size={size} bytes")
    else:
        # Preserve explicit ESP32 CSV configuration; support legacy local CSV.
        partitions_path = Path(__file__).parent / PARTITIONS_USER_FILENAME
        if partitions_path.exists() and not (CORE.config or {}).get("esp32", {}).get(esp32.CONF_PARTITIONS):
            add_extra_build_file(PARTITIONS_USER_FILENAME, partitions_path)

    if fs_is(config, CONF_LITTLEFS) and not is_idf_framework():
       cg.add_library("LittleFS", None)
    elif fs_is(config, CONF_SPIFFS) and not is_idf_framework():
       # Явно подключаем библиотеку SPIFFS из Arduino Core (включая путь к SPIFFS.h).
       cg.add_library("SPIFFS", None)
    elif fs_is(config, CONF_FFAT) :
       cg.add_library("FFat", None)
       add_idf_sdkconfig_option("CONFIG_FATFS_LONG_FILENAMES",True)
       add_idf_sdkconfig_option("CONFIG_FATFS_MAX_LFN",255)
       add_idf_sdkconfig_option("CONFIG_FATFS_LFN_STACK",True)

    cg.add_define("HTTPFS_FILE_SYSTEM", config[CONF_FILE_SYSTEM])
    if config[CONF_HTTP_REPORT] == False:
       cg.add_define("HTTPFS_NO_EXT_REASON")
    # Настройки авторизации передаём во время инициализации, а не через
    # макросы компилятора: это сохраняет пароли со спецсимволами и не
    # подставляет их в определения препроцессора.
    if config.get(CONF_WEB_AUTH) is not False:
        if CONF_AUTH in config:
            auth = config[CONF_AUTH]
            cg.add_define("USE_WEBSERVER_AUTH")
            cg.add(var.set_auth(auth[CONF_USERNAME], auth[CONF_PASSWORD]))
        else:
            web_conf = (CORE.config or {}).get("web_server")
            web_auth = web_conf.get("auth") if web_conf is not None else None
            if web_auth is not None:
                cg.add(var.set_auth(web_auth[CONF_USERNAME], web_auth[CONF_PASSWORD]))
