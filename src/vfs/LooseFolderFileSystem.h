#pragma once

#include "vfs/VfsppNativeFileSystem.h"

#include <algorithm>
#include <memory>
#include <string>
#include <unordered_map>
#include <utility>

namespace geck {

/// A folder of loose game files, whose names are found whatever their capitals, as the game finds them:
/// Fallout 1 keeps its loose maps in DATA\MAPS, and Fallout: Yesterday its proto lists in proto\SCENERY.
/// With vfspp's own folder file system, which this wraps, such a file isn't there, and an archive under
/// it silently answers with its older copy (Yesterday's maps then named protos past the end of the list).
/// DatReader does the same for archives, by lower-casing their names. Listings keep the names on disk.
class LooseFolderFileSystem final : public vfspp::IFileSystem {
public:
    LooseFolderFileSystem(const std::string& aliasPath, const std::string& basePath)
        : _folder(aliasPath, basePath) {
    }

    [[nodiscard]] bool Initialize() override {
        if (!_folder.Initialize()) {
            return false;
        }
        std::unordered_map<std::string, std::string> names;
        for (const auto& file : _folder.GetFilesList()) {
            std::string key = lowerCase(file.VirtualPath());
            if (key != file.VirtualPath()) {
                names.emplace(std::move(key), file.VirtualPath());
            }
        }
        _nameOnDisk = std::move(names);
        return true;
    }

    void Shutdown() override { _folder.Shutdown(); }
    [[nodiscard]] bool IsInitialized() const override { return _folder.IsInitialized(); }
    [[nodiscard]] const std::string& BasePath() const override { return _folder.BasePath(); }
    [[nodiscard]] const std::string& VirtualPath() const override { return _folder.VirtualPath(); }
    [[nodiscard]] FilesList GetFilesList() const override { return _folder.GetFilesList(); }
    [[nodiscard]] bool IsReadOnly() const override { return _folder.IsReadOnly(); }

    vfspp::IFilePtr OpenFile(const std::string& virtualPath, vfspp::IFile::FileMode mode) override {
        return _folder.OpenFile(onDisk(virtualPath), mode);
    }
    void CloseFile(vfspp::IFilePtr file) override { _folder.CloseFile(std::move(file)); }
    vfspp::IFilePtr CreateFile(const std::string& virtualPath) override { return _folder.CreateFile(onDisk(virtualPath)); }
    bool RemoveFile(const std::string& virtualPath) override { return _folder.RemoveFile(onDisk(virtualPath)); }
    bool CopyFile(const std::string& source, const std::string& destination, bool overwrite = false) override {
        return _folder.CopyFile(onDisk(source), onDisk(destination), overwrite);
    }
    bool RenameFile(const std::string& source, const std::string& destination) override {
        return _folder.RenameFile(onDisk(source), onDisk(destination));
    }
    [[nodiscard]] bool IsFileExists(const std::string& virtualPath) const override {
        return _folder.IsFileExists(onDisk(virtualPath));
    }

private:
    static std::string lowerCase(std::string text) {
        std::transform(text.begin(), text.end(), text.begin(),
            [](char c) { return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c; });
        return text;
    }

    /// The name as given when it is there (or nowhere), else the one that differs only in its capitals.
    std::string onDisk(const std::string& virtualPath) const {
        if (!_nameOnDisk.empty() && !_folder.IsFileExists(virtualPath)) {
            const std::string key = lowerCase(virtualPath);
            if (const auto it = _nameOnDisk.find(key); it != _nameOnDisk.end()) {
                return it->second;
            }
            if (_folder.IsFileExists(key)) {
                return key;
            }
        }
        return virtualPath;
    }

    vfspp::NativeFileSystem<vfspp::MultiThreadedPolicy> _folder;
    std::unordered_map<std::string, std::string> _nameOnDisk; ///< lower-case name -> the name, where they differ
};

} // namespace geck
