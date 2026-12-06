#pragma once
#ifdef HTTPFS_USE_ESP_IDF
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <dirent.h>
#include <sys/stat.h>
#include <cerrno>
#include <string>
#include <utility>
#include "esp_spiffs.h"
#ifndef HTTPFS_PARTITION_LABEL
#define HTTPFS_PARTITION_LABEL "spiffs"
#endif
#include "esp_partition.h"
#include "esp_log.h"

namespace esphome::httpfs {
class IdfFile {
 public:
  IdfFile() = default;
  IdfFile(FILE *f, std::string path) : fp_(f), path_(std::move(path)) {}
  explicit IdfFile(DIR *d) : dir_(d) {}
  ~IdfFile() { close(); }
  IdfFile(const IdfFile &) = delete;
  IdfFile &operator=(const IdfFile &) = delete;
  IdfFile(IdfFile &&o) noexcept { *this = std::move(o); }
  IdfFile &operator=(IdfFile &&o) noexcept {
    if (this != &o) { close(); fp_=std::exchange(o.fp_,nullptr); dir_=std::exchange(o.dir_,nullptr); path_=std::move(o.path_); }
    return *this;
  }
  explicit operator bool() const { return fp_ || dir_; }
  void close() { if(fp_) fclose(fp_); if(dir_) closedir(dir_); fp_=nullptr; dir_=nullptr; }
  void flush() { if (fp_) std::fflush(fp_); }
  bool isDirectory() const { return dir_ != nullptr; }
  const char *name() const { return path_.c_str(); }
  size_t size() const { if(!fp_) return 0; auto p=ftell(fp_); fseek(fp_,0,SEEK_END); auto n=ftell(fp_); fseek(fp_,p,SEEK_SET); return n<0?0:static_cast<size_t>(n); }
  // Перемещение по файлу и получение текущей позиции (как в Arduino fs::File).
  bool seek(uint32_t pos) { return fp_ && std::fseek(fp_, static_cast<long>(pos), SEEK_SET) == 0; }
  size_t position() const {
    if (!fp_) return 0;
    const long pos = std::ftell(fp_);
    return pos < 0 ? 0 : static_cast<size_t>(pos);
  }
  int available() { return fp_ && !feof(fp_) && ftell(fp_) < static_cast<long>(size()); }
  int read() { return fp_ ? fgetc(fp_) : -1; }
  size_t read(uint8_t *buf, size_t len) { return fp_ ? fread(buf, 1, len, fp_) : 0; }
  size_t write(const uint8_t *buf,size_t len) { return fp_ ? fwrite(buf,1,len,fp_) : 0; }
  IdfFile openNextFile() {
    if(!dir_) return {};
    struct dirent *e;
    while((e=readdir(dir_))) {
      if(!strcmp(e->d_name,".") || !strcmp(e->d_name,"..")) continue;
      std::string name="/"; name+=e->d_name;
      std::string full="/spiffs"+name;
      FILE *f=fopen(full.c_str(),"rb");
      if(f) return IdfFile(f,std::move(name));
    }
    return {};
  }
 private:
  FILE *fp_{nullptr}; DIR *dir_{nullptr}; std::string path_;
};
class IdfSpiffs {
 public:
  bool begin() {
    if(mounted_) return true;
    esp_vfs_spiffs_conf_t conf{};
    conf.base_path="/spiffs"; conf.partition_label=HTTPFS_PARTITION_LABEL; conf.max_files=8; conf.format_if_mount_failed=false;
    const auto *part = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_SPIFFS, HTTPFS_PARTITION_LABEL);
    if (!part) { ESP_LOGE("httpfs.storage", "SPIFFS partition not found"); return false; }
    ESP_LOGI("httpfs.storage", "SPIFFS offset=0x%lx size=%lu", (unsigned long)part->address, (unsigned long)part->size);
    const esp_err_t err = esp_vfs_spiffs_register(&conf);
    mounted_ = err == ESP_OK;
    ESP_LOGI("httpfs.storage", "Mount: %s", esp_err_to_name(err));
    return mounted_;
  }
  bool format() {
    if (mounted_) { esp_vfs_spiffs_unregister(HTTPFS_PARTITION_LABEL); mounted_=false; }
    const esp_err_t err = esp_spiffs_format(HTTPFS_PARTITION_LABEL);
    ESP_LOGI("httpfs.storage", "Format: %s", esp_err_to_name(err));
    if (err != ESP_OK) return false;
    return begin();
  }
  bool empty_checked() {
    DIR *dir = opendir("/spiffs");
    if (!dir) return false;
    bool empty = true;
    errno = 0;
    while (auto *entry = readdir(dir)) {
      if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, "..")) { empty = false; break; }
    }
    if (errno != 0) empty = false;
    closedir(dir);
    return empty;
  }
  size_t totalBytes() { size_t t=0,u=0; if (!info(t,u)) return 0; return t; }
  size_t usedBytes() { size_t t=0,u=0; if (!info(t,u)) return 0; return u; }
  bool exists(const char *p) { struct stat st{}; return stat(full(p).c_str(),&st)==0; }
  bool remove(const char *p) { return ::remove(full(p).c_str())==0; }
  bool rename(const char *a,const char *b) { return ::rename(full(a).c_str(),full(b).c_str())==0; }
  IdfFile open(const char *p, const char *mode="rb", bool create=false) {
    if(!strcmp(p,"/")) return IdfFile(opendir("/spiffs"));
    return IdfFile(fopen(full(p).c_str(),mode),p);
  }
 private:
  bool info(size_t &t, size_t &u) {
    const esp_err_t err = esp_spiffs_info(HTTPFS_PARTITION_LABEL, &t, &u);
    if (err != ESP_OK && err != last_info_error_) ESP_LOGE("httpfs.storage", "Info: %s", esp_err_to_name(err));
    last_info_error_ = err;
    return err == ESP_OK;
  }
  esp_err_t last_info_error_{ESP_OK};
  std::string full(const char *p) const { return std::string("/spiffs")+(p[0]=='/'?"":"/")+p; }
  bool mounted_{false};
};
inline IdfSpiffs idf_spiffs;
} // namespace esphome::httpfs
#endif
