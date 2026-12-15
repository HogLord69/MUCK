#include "BundledSetup.h"

#include "ui/Settings.h"
#include "ui/assets/ModToolsRunner.h"

#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QSaveFile>
#include <QString>

#include <spdlog/spdlog.h>

#include <algorithm>

namespace geck::bundled_setup {

namespace {

    QString toQString(const std::filesystem::path& path) {
        return QString::fromStdU16String(path.u16string());
    }

    /// Windows reads C:\MUCK and c:/muck/ as one folder.
    QString sameFolderKey(const std::filesystem::path& folder) {
        QString key = toQString(folder.lexically_normal()).replace(u'\\', u'/').toLower();
        while (key.endsWith(u'/')) {
            key.chop(1);
        }
        return key;
    }

    bool isInside(const std::filesystem::path& path, const std::filesystem::path& folder) {
        return sameFolderKey(path).startsWith(sameFolderKey(folder) + u'/');
    }

    QJsonObject readObject(const std::filesystem::path& file) {
        QFile json(toQString(file));
        return json.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(json.readAll()).object() : QJsonObject();
    }

} // namespace

bool joinConfig(const std::filesystem::path& workflow) {
    const QJsonObject full = readObject(workflow / "config.full.json");
    if (full.isEmpty()) {
        return false;
    }
    const std::filesystem::path file = workflow / "config.json";
    QJsonObject config = readObject(file);
    if (config.isEmpty() && QFile::exists(toQString(file)) && QFile(toQString(file)).size() > 2) {
        return false; // there, and not to be read: the tools say so, and it is not written over
    }
    const QJsonObject before = config;
    for (auto it = full.constBegin(); it != full.constEnd(); ++it) {
        if (it.key() != "games" && (!config.contains(it.key()) || config.value(it.key()).toString(" ").isEmpty())) {
            config.insert(it.key(), it.value());
        }
    }
    QJsonObject games = full.value("games").toObject();
    const QJsonObject own = before.value("games").toObject();
    for (auto it = own.constBegin(); it != own.constEnd(); ++it) {
        games.insert(it.key(), it.value());
    }
    config.insert("games", games);
    if (config == before) {
        return false;
    }
    QSaveFile out(toQString(file));
    return out.open(QIODevice::WriteOnly) && out.write(QJsonDocument(config).toJson()) > 0 && out.commit();
}

std::filesystem::path workflowFolder(const std::filesystem::path& applicationDir) {
    const std::filesystem::path workflow = applicationDir / "workflow";
    if (!ModToolsRunner::isModToolsRoot(workflow)) {
        return {};
    }
    if (!readObject(workflow / "config.json").value("bundle").toBool()) {
        return {};
    }
    if (!isInside(ModToolsRunner::workingCopyFolder(workflow), applicationDir) || ModToolsRunner::workingCopyDataPaths(workflow).empty()) {
        return {};
    }
    return workflow.lexically_normal();
}

bool apply(Settings& settings, const std::filesystem::path& applicationDir) {
    joinConfig(applicationDir / "workflow");
    const std::filesystem::path workflow = workflowFolder(applicationDir);
    if (workflow.empty() || settings.isBrowsingAnotherGame()) {
        return false;
    }
    if (sameFolderKey(settings.getBundleFolder()) == sameFolderKey(applicationDir)) {
        return false; // set up before: what the user changed since is theirs
    }
    settings.backUpBeforeBundle();
    settings.setDataPaths(ModToolsRunner::workingCopyDataPaths(workflow));
    settings.setModToolsRoot(workflow);
    settings.setPythonExecutable(QString()); // the one that comes with it
    if (!settings.isGameLocationValid()) {
        settings.autoDetectGameLocation(); // the user's own game, for the Play button
    }
    settings.setBundleFolder(applicationDir.lexically_normal());
    spdlog::info("Set up from the full download in {}", toQString(applicationDir).toStdString());
    return true;
}

} // namespace geck::bundled_setup
