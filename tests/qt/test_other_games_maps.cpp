#include <catch2/catch_test_macros.hpp>

#include "Application.h"
#include "format/map/Map.h"
#include "reader/map/MapReader.h"
#include "resource/GameResources.h"
#include "resource/MapCompleteness.h"
#include "resource/ResourceInitializer.h"
#include "ui/Settings.h"
#include "ui/assets/ModToolsRunner.h"
#include "ui/core/EditorWidget.h"
#include "ui/core/MainWindow.h"
#include "ui/dialogs/MapBrowserDialog.h"
#include "ui/panels/FileBrowserPanel.h"
#include "ui/widgets/SFMLWidget.h"
#include "writer/map/MapWriter.h"

#include <QAction>
#include <QApplication>
#include <QComboBox>
#include <QDialogButtonBox>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QInputDialog>
#include <QLineEdit>
#include <QListWidget>
#include <QMenu>
#include <QMessageBox>
#include <QMouseEvent>
#include <QPushButton>
#include <QStackedWidget>
#include <QTemporaryDir>
#include <QTimer>
#include <QWheelEvent>

#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <functional>
#include <memory>

// Another game's maps opened in M.U.C.K.'s own window, on the real games. Hidden: run it by name,
//
//   set GECKO_GAMES_OWN=<the data paths of the user's own game, lowest first, ;-separated>
//   set GECKO_GAMES_FO1=<a Fallout 1 folder>                            only read
//   set GECKO_GAMES_FO1_MAPS=<a folder with loose copies of its maps>   THROWAWAY: they are saved over
//   set GECKO_GAMES_SHOTS=<a folder for pictures>
//   set GECKO_GAMES_ONLY=<part of a game's name>                        for the test of every other game
//   set GECKO_GAMES_PART=<1/4: the first of four runs side by side>     the same test, a share of the maps
//   set GECKO_GAMES_COPY=<a Fallout 1 map copied with workflow/tools/copy_map.py>   THROWAWAY: it is saved over
//   set GECKO_GAMES_PROJECT=<the folder of GECKO_GAMES_TOOLS when it is a THROWAWAY one: a map is copied into its mod>
//   set GECKO_GAMES_TOOLS=<a map workflow folder>                       the full download's games, not the project's
//   qt_tests "[.games]"
//
// A Fallout 1 install has only .edg files in DATA\MAPS (its maps are inside MASTER.DAT), and Browse Maps
// used to refuse another game's maps, so there was no way to open one.

namespace {

QString env(const char* name) {
    return qEnvironmentVariable(name);
}

void wait(int ms, const std::function<bool()>& done = {}) {
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < ms && !(done && done())) {
        QApplication::processEvents(QEventLoop::AllEvents, 20);
    }
}

QByteArray bytesOf(const QString& path) {
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}

/// The window as the app sets it up on the user's own game, with every box it puts up answered:
/// messages are noted and closed, and Browse Maps does what `browse` says.
struct Driver {
    std::shared_ptr<geck::Settings> settings = std::make_shared<geck::Settings>();
    std::shared_ptr<geck::resource::GameResources> resources = std::make_shared<geck::resource::GameResources>();
    std::unique_ptr<geck::MainWindow> window;
    QStringList said;
    std::function<void(geck::MapBrowserDialog&)> browse;
    QStringList names; ///< what a box that asks for a name is answered, one after another; cancelled when none is left
    QTimer answers;

    Driver() {
        std::vector<std::filesystem::path> own;
        for (const QString& path : env("GECKO_GAMES_OWN").split(';', Qt::SkipEmptyParts)) {
            own.emplace_back(path.toStdU16String());
        }
        settings->setDataPaths(own);
        if (!env("GECKO_GAMES_TOOLS").isEmpty()) {
            settings->setModToolsRoot(env("GECKO_GAMES_TOOLS").toStdU16String());
        }
        resources->files().addDataPath(geck::Application::getResourcesPath());
        // with what the mod tools mount on top, as Application does at startup and coming back does too
        for (const auto& path : geck::ModToolsRunner::withToolsData(own,
                 geck::ModToolsRunner::resolveRoot(settings->getModToolsRoot()), false)) {
            resources->files().addDataPath(path);
        }
        geck::ResourceInitializer::loadEssentialLstFiles(*resources);
        window = std::make_unique<geck::MainWindow>(resources, settings);
        window->resize(1400, 900);
        window->show();
        window->startGameLoop();
        QObject::connect(&answers, &QTimer::timeout, window.get(), [this]() {
            if (auto* menu = qobject_cast<QMenu*>(QApplication::activePopupWidget())) { // a right click's
                menu->close();
                return;
            }
            QWidget* box = QApplication::activeModalWidget();
            if (auto* message = qobject_cast<QMessageBox*>(box)) {
                said << message->windowTitle() + ": " + message->text();
                message->reject();
            } else if (auto* maps = qobject_cast<geck::MapBrowserDialog*>(box)) {
                browse ? browse(*maps) : maps->reject();
            } else if (auto* asks = qobject_cast<QInputDialog*>(box)) {
                said << asks->windowTitle() + "? " + asks->labelText();
                if (names.isEmpty()) {
                    asks->reject();
                } else {
                    asks->setTextValue(names.takeFirst());
                    asks->accept();
                }
            }
        });
        answers.start(20);
    }

    geck::EditorWidget* editor() const {
        return qobject_cast<geck::EditorWidget*>(window->findChild<QStackedWidget*>()->currentWidget());
    }
    QString mapName() const {
        auto* shown = editor();
        return shown && shown->getMap() ? QString::fromStdString(shown->getMap()->filename()).toLower() : QString();
    }
    bool on(const QString& game) const { return window->windowTitle().contains(" - " + game + " - "); }
    QAction* back() const { return window->findChild<QAction*>("backToOwnGame"); }
    void shot(const QString& name) {
        if (!env("GECKO_GAMES_SHOTS").isEmpty()) {
            editor()->centerViewOnPlayerPosition();
            wait(700);
            CHECK(window->grab().save(QDir(env("GECKO_GAMES_SHOTS")).filePath(name)));
        }
    }
    /// The art, tiles and scripts the open map names that the loaded game lacks.
    size_t missing() const { return geck::resource::scanMapCompleteness(window->resources(), *editor()->getMap()).missingCount(); }
};

/// The dialog's Game list put on `label`, or (once there) its map `name` picked and opened.
void pickMap(geck::MapBrowserDialog& dialog, const QString& label, const QString& name) {
    auto* games = dialog.findChild<QComboBox*>("mapBrowserGame");
    const int row = games->findText(label);
    REQUIRE(row >= 0);
    if (games->currentIndex() != row) {
        games->setCurrentIndex(row);
        return; // opened again on that game
    }
    auto* grid = dialog.findChild<QListWidget*>();
    for (int i = 0; i < grid->count(); ++i) {
        if (name.isEmpty() || grid->item(i)->text().compare(name, Qt::CaseInsensitive) == 0) {
            grid->setCurrentRow(i);
            auto* open = dialog.findChild<QDialogButtonBox*>()->button(QDialogButtonBox::Open);
            REQUIRE(open->isEnabled());
            open->click();
            return;
        }
    }
    FAIL("no map " << name.toStdString() << " in " << label.toStdString());
}

} // namespace

TEST_CASE("Fallout 1's maps open in the window", "[.games]") {
    if (env("GECKO_GAMES_OWN").isEmpty() || env("GECKO_GAMES_FO1").isEmpty()) {
        SKIP("set GECKO_GAMES_OWN and GECKO_GAMES_FO1");
    }
    const QDir fallout1(env("GECKO_GAMES_FO1"));
    Driver muck;
    muck.window->getFileBrowserPanel()->fileDoubleClicked("maps/artemple.map"); // a map of the user's own, open first
    REQUIRE(muck.mapName() == "artemple.map");
    REQUIRE(muck.back() != nullptr);
    const size_t missingBefore = muck.missing(); // of the user's own map: nothing changes by going and coming back
    CHECK_FALSE(muck.back()->isVisible());

    SECTION("an .edg picked in its MAPS folder, and back") {
        muck.window->openMapFile(fallout1.filePath("DATA/MAPS/SHADYE.edg").toStdString());
        CAPTURE(muck.said.join(" | ").toStdString());
        CHECK(muck.said.isEmpty());
        REQUIRE(muck.mapName() == "shadye.map");
        CHECK(muck.on("Fallout 1"));
        CHECK(muck.missing() <= 1); // the child's sprite, which GOG's Fallout 1 is sold without
        CHECK(muck.back()->isVisible());
        CHECK_FALSE(muck.window->findChild<QPushButton*>("shownGame")->isHidden());
        CHECK_FALSE(muck.settings->resolveWritableDataPath().has_value());
        muck.shot("shady_sands.png");

        muck.back()->trigger();
        CHECK(muck.mapName() == "artemple.map"); // the map that was open
        CHECK_FALSE(muck.on("Fallout 1"));
        CHECK_FALSE(muck.back()->isVisible());
        CHECK(muck.missing() == missingBefore);
        CHECK(muck.said.isEmpty());
    }

    SECTION("a file that is no map says so") {
        muck.window->openMapFile(fallout1.filePath("webcache.zip").toStdString());
        REQUIRE(muck.said.size() == 1);
        CHECK(muck.said.front().startsWith("Not a Map: webcache.zip isn't a map."));
        CHECK(muck.mapName() == "artemple.map");
        CHECK_FALSE(muck.on("Fallout 1"));
    }

    SECTION("its MASTER.DAT shows its maps to pick from") {
        muck.browse = [](geck::MapBrowserDialog& dialog) { pickMap(dialog, "Fallout 1", "vault13"); };
        muck.window->openMapFile(fallout1.filePath("MASTER.DAT").toStdString());
        CAPTURE(muck.said.join(" | ").toStdString());
        REQUIRE(muck.mapName() == "vault13.map");
        CHECK(muck.on("Fallout 1"));
        CHECK(muck.missing() == 0);
        muck.shot("vault13.png");
    }

    SECTION("every one of them opens, whole") {
        QStringList failed;
        QStringList lacking;
        const QStringList edges = QDir(fallout1.filePath("DATA/MAPS")).entryList({ "*.edg" }, QDir::Files);
        int opened = 0;
        for (const QString& edge : edges) {
            muck.said.clear();
            muck.window->openMapFile(fallout1.filePath("DATA/MAPS/" + edge).toStdString());
            if (muck.mapName() != QFileInfo(edge).completeBaseName().toLower() + ".map" || !muck.said.isEmpty()) {
                failed << edge + " (" + muck.said.join(" | ") + ")";
                continue;
            }
            ++opened;
            if (const size_t missing = muck.missing(); missing > 0) {
                lacking << QString("%1 %2").arg(edge).arg(missing);
            }
        }
        WARN(opened << " of " << edges.size() << " opened; lacking something: " << lacking.join(", ").toStdString());
        CAPTURE(failed.join("\n").toStdString());
        CHECK(failed.isEmpty());
        CHECK(opened > 60);
    }

    SECTION("loose maps open on Fallout 1 and are saved as they were") {
        const QDir loose(env("GECKO_GAMES_FO1_MAPS"));
        const QStringList maps = env("GECKO_GAMES_FO1_MAPS").isEmpty() ? QStringList() : loose.entryList({ "*.map" }, QDir::Files);
        if (maps.isEmpty()) {
            SKIP("set GECKO_GAMES_FO1_MAPS");
        }
        // Not in a game's folder: the Fallout 1 the tools list, or the one used before, is taken.
        muck.window->openMapFile(fallout1.filePath("DATA/MAPS/SHADYE.edg").toStdString());
        muck.back()->trigger();
        REQUIRE_FALSE(muck.on("Fallout 1"));
        // Read and written with no editor between: what is in the file, less the leftover memory in the slots of
        // its script lists that hold no script, which no game reads and the writer does not keep.
        QTemporaryDir tmp;
        const auto plain = [&muck, &tmp](const QString& path) {
            auto& resources = muck.window->resources();
            geck::MapReader reader([&resources](uint32_t pid) { return resources.loadPro(pid); });
            const auto map = reader.openFile(std::filesystem::path(path.toStdString()));
            REQUIRE(map != nullptr);
            const QString copy = tmp.filePath("plain.map");
            {
                geck::MapWriter writer([&resources](int32_t pid) { return resources.loadPro(static_cast<uint32_t>(pid)); });
                writer.openFile(copy.toStdString());
                REQUIRE(writer.write(map->getMapFile()));
            }
            return bytesOf(copy);
        };
        QStringList changed;
        for (const QString& map : maps) {
            const QString path = loose.filePath(map);
            muck.window->openMapFile(path.toStdString());
            REQUIRE(muck.mapName() == map.toLower());
            REQUIRE(muck.on("Fallout 1"));
            const QByteArray before = plain(path);
            REQUIRE(!before.isEmpty());
            REQUIRE(muck.editor()->saveMap({}));
            if (bytesOf(path) != before) {
                changed << map;
            }
        }
        CAPTURE(changed.join(", ").toStdString(), muck.said.join(" | ").toStdString());
        CHECK(changed.isEmpty());
        CHECK(muck.said.isEmpty());
    }
}

TEST_CASE("Browse Maps opens a map of every other game", "[.games]") {
    if (env("GECKO_GAMES_OWN").isEmpty()) {
        SKIP("set GECKO_GAMES_OWN");
    }
    Driver muck;
    QStringList labels;
    muck.browse = [&labels](geck::MapBrowserDialog& dialog) {
        auto* games = dialog.findChild<QComboBox*>("mapBrowserGame");
        for (int i = 1; i < games->count(); ++i) {
            labels << games->itemText(i);
        }
        dialog.reject();
    };
    auto* openBrowser = [&muck]() -> QAction* {
        for (auto* action : muck.window->findChildren<QAction*>()) {
            if (action->text() == "&Browse Maps...") {
                return action;
            }
        }
        return nullptr;
    }();
    REQUIRE(openBrowser != nullptr);
    openBrowser->trigger();
    CHECK(labels.contains("Fallout 1"));

    // one game a run, so they can run side by side: GECKO_GAMES_ONLY=<part of its label>
    for (const QString& label : labels.filter(env("GECKO_GAMES_ONLY"), Qt::CaseInsensitive)) {
        muck.said.clear();
        bool empty = false;
        muck.browse = [&muck, &label, &empty](geck::MapBrowserDialog& dialog) {
            auto* games = dialog.findChild<QComboBox*>("mapBrowserGame");
            if (!muck.said.isEmpty()) { // the game didn't load, and it said why: asking again would go on for ever
                dialog.reject();
                return;
            }
            if (games->currentText() == label && dialog.findChild<QListWidget*>()->count() == 0) {
                empty = true;
                dialog.reject();
                return;
            }
            pickMap(dialog, label, QString());
        };
        openBrowser->trigger();
        if (empty) {
            WARN(label.toStdString() << " has no maps");
            continue;
        }
        CAPTURE(label.toStdString(), muck.said.join(" | ").toStdString());
        CHECK(muck.window->windowTitle().contains(label));
        if (!muck.window->windowTitle().contains(label)) {
            continue;
        }

        // and all of its maps, from the file browser
        QStringList failed;
        int opened = 0;
        const QStringList part = env("GECKO_GAMES_PART").split('/');
        const int runs = part.size() == 2 ? std::max(1, part[1].toInt()) : 1;
        const int run = part.size() == 2 ? part[0].toInt() - 1 : 0;
        int number = 0;
        auto maps = muck.window->resources().files().list("*.map");
        std::sort(maps.begin(), maps.end()); // the same shares in every run
        for (const auto& path : maps) {
            if (number++ % runs != run) {
                continue;
            }
            muck.said.clear();
            muck.window->getFileBrowserPanel()->fileDoubleClicked(QString::fromStdString(path.generic_string()));
            const QString name = QString::fromStdString(path.filename().string()).toLower();
            if (muck.mapName() == name && muck.said.isEmpty()) {
                ++opened;
            } else {
                failed << name + " (" + muck.said.join(" | ").left(300) + ")";
            }
        }
        WARN(label.toStdString() << ": " << opened << " maps opened, " << failed.size() << " not: " << failed.join("; ").toStdString());
    }

    muck.said.clear();
    muck.browse = [](geck::MapBrowserDialog& dialog) { pickMap(dialog, "Your game", "artemple"); };
    openBrowser->trigger(); // the user's own maps, from another game's window
    CHECK(muck.mapName() == "artemple.map");
    CHECK_FALSE(muck.back()->isVisible());
}

namespace {

/// What is being done, on stderr at once: when the program dies, the last line says at which step.
void step(const QString& what) {
    std::fprintf(stderr, "[step] %s\n", what.toUtf8().constData());
}

void mouse(QWidget* on, QEvent::Type type, QPoint at, Qt::MouseButton button, Qt::MouseButtons held) {
    QMouseEvent event(type, at, on->mapToGlobal(QPointF(at)), button, held, Qt::NoModifier);
    QApplication::sendEvent(on, &event);
}

/// The map gone over with the mouse: moved, clicked, right-clicked, dragged and zoomed on `rows` rows.
void useMap(QWidget* view, int rows, bool clicks) {
    for (int y = 1; y <= rows; ++y) {
        for (int x = 1; x <= rows * 2; ++x) {
            const QPoint at(view->width() * x / (rows * 2 + 1), view->height() * y / (rows + 1));
            mouse(view, QEvent::MouseMove, at, Qt::NoButton, Qt::NoButton);
            if (clicks) {
                for (const auto button : { Qt::LeftButton, Qt::RightButton }) {
                    mouse(view, QEvent::MouseButtonPress, at, button, button);
                    mouse(view, QEvent::MouseButtonRelease, at, button, Qt::NoButton);
                }
            }
        }
        wait(20);
    }
    const QPoint a(view->width() / 4, view->height() / 4);
    const QPoint b(view->width() * 3 / 4, view->height() * 3 / 4);
    for (const auto button : { Qt::LeftButton, Qt::RightButton, Qt::MiddleButton }) {
        mouse(view, QEvent::MouseButtonPress, a, button, button);
        for (int i = 1; i <= 8; ++i) {
            mouse(view, QEvent::MouseMove, a + (b - a) * i / 8, Qt::NoButton, button);
            wait(10);
        }
        mouse(view, QEvent::MouseButtonRelease, b, button, Qt::NoButton);
    }
    for (const int turn : { 120, 120, -120, -120, -120, -120, 120, 120 }) {
        QWheelEvent event(QPointF(b), view->mapToGlobal(QPointF(b)), QPoint(), QPoint(0, turn), Qt::NoButton, Qt::NoModifier,
            Qt::NoScrollPhase, false);
        QApplication::sendEvent(view, &event);
        wait(20);
    }
}

/// Whether the map's window shows a map: black is what it shows when the graphics card's connection is gone.
bool isDrawn(QWidget* view) {
    const QImage image = view->grab().toImage().scaled(80, 60).convertToFormat(QImage::Format_RGB32);
    int lit = 0;
    for (int y = 0; y < image.height(); ++y) {
        for (int x = 0; x < image.width(); ++x) {
            lit += qGray(image.pixel(x, y)) > 12 ? 1 : 0;
        }
    }
    return lit > image.width() * image.height() / 20;
}

} // namespace

// The pass that draws the thumbnails starts by itself five seconds after the program does, before any map is open on a
// first run, and ends while the user is on one. Windows takes a thread's windows with it when the thread ends, the
// hidden one the graphics connection of the whole program hangs on among them if that thread was the first to draw.
TEST_CASE("a map stays drawn when the thumbnail pass that began before it ends", "[.games]") {
    if (env("GECKO_GAMES_OWN").isEmpty()) {
        SKIP("set GECKO_GAMES_OWN");
    }
    Driver muck;
    step("the thumbnail pass starts");
    muck.window->startThumbnailPrewarm();
    wait(env("GECKO_GAMES_PREWARM_MS").isEmpty() ? 25000 : env("GECKO_GAMES_PREWARM_MS").toInt());
    step("a map of the user's own is opened meanwhile");
    muck.window->getFileBrowserPanel()->fileDoubleClicked("maps/artemple.map");
    REQUIRE(muck.mapName() == "artemple.map");
    auto* view = muck.editor()->findChild<geck::SFMLWidget*>();
    muck.editor()->centerViewOnPlayerPosition();
    wait(700);
    CHECK(isDrawn(view));
    step("the pass ends");
    muck.window->startThumbnailPrewarm(); // the one before is stopped, and waited for
    muck.editor()->centerViewOnPlayerPosition();
    wait(1500);
    CHECK(isDrawn(view));
    step("the mouse over the map");
    useMap(view, 6, true);
    CHECK(isDrawn(view));
    step("done");
}

// Opening a map is not using it: here the notice about its missing art is up and closed, the mouse goes all over it,
// the View menu is switched on and off, and other maps are opened from it by every way there is.
//   set GECKO_GAMES_MAP=<a map's name>    another than Shady Sands, the one with children on it
TEST_CASE("a Fallout 1 map used as a person uses it", "[.games]") {
    if (env("GECKO_GAMES_OWN").isEmpty() || env("GECKO_GAMES_FO1").isEmpty()) {
        SKIP("set GECKO_GAMES_OWN and GECKO_GAMES_FO1");
    }
    const QDir fallout1(env("GECKO_GAMES_FO1"));
    const QString name = env("GECKO_GAMES_MAP").isEmpty() ? QString("shadye") : env("GECKO_GAMES_MAP").toLower();
    Driver muck;
    const auto view = [&muck]() { return muck.editor()->findChild<geck::SFMLWidget*>(); };
    const auto action = [&muck](const QString& text) -> QAction* {
        for (auto* found : muck.window->findChildren<QAction*>()) {
            if (found->text().remove('&') == text) {
                return found;
            }
        }
        return nullptr;
    };
    muck.browse = [&name](geck::MapBrowserDialog& dialog) { pickMap(dialog, "Fallout 1", name); };

    step("Browse Maps, Fallout 1, " + name);
    muck.window->openMapFile(fallout1.filePath("MASTER.DAT").toStdString());
    REQUIRE(muck.mapName() == name + ".map");
    wait(1500);
    muck.shot(name + "_first_map_of_the_session.png");
    CHECK(isDrawn(view()));
    step("the mouse over it, with the notice up");
    useMap(view(), 6, false);
    // Children alone put up no notice, and none of another game's says to install the Restoration Project.
    if (auto* notice = muck.window->findChild<QMessageBox*>("missingArtNotice")) {
        CHECK(muck.missing() > 1);
        CHECK_FALSE(notice->text().contains("Restoration Project"));
        step("the notice's OK");
        notice->accept();
        wait(100);
    }

    SECTION("the mouse on every floor") {
        for (const char* floor : { "Elevation 1", "Elevation 2", "Elevation 3" }) {
            auto* go = action(floor);
            step(QString(floor) + (go == nullptr ? ": no such action" : go->isEnabled() ? ""
                                                                                        : ": not on this map"));
            if (go != nullptr && go->isEnabled()) {
                go->trigger();
            }
            wait(100);
            useMap(view(), 12, true);
        }
        muck.editor()->centerViewOnPlayerPosition();
        step("the mouse round the start");
        useMap(view(), 20, true);
    }

    SECTION("everything in the View menu") {
        QMenu* menu = nullptr;
        for (auto* found : muck.window->findChildren<QMenu*>()) {
            if (found->title().remove('&') == "View") {
                menu = found;
            }
        }
        REQUIRE(menu != nullptr);
        for (int time = 0; time < 2; ++time) {
            for (QAction* item : menu->actions()) {
                if (item->isSeparator() || item->menu() != nullptr || !item->isEnabled()) {
                    continue;
                }
                step("View > " + item->text());
                item->trigger();
                wait(400);
            }
        }
        useMap(view(), 6, true);
    }

    SECTION("a second map, by every way there is") {
        step("an .edg of the same game");
        muck.window->openMapFile(fallout1.filePath("DATA/MAPS/VAULT13.edg").toStdString());
        REQUIRE(muck.mapName() == "vault13.map");
        useMap(view(), 6, true);
        step("the file browser");
        muck.window->getFileBrowserPanel()->fileDoubleClicked("maps/junkent.map");
        REQUIRE(muck.mapName() == "junkent.map");
        step("MASTER.DAT again");
        muck.window->openMapFile(fallout1.filePath("MASTER.DAT").toStdString());
        REQUIRE(muck.mapName() == name + ".map");
        useMap(view(), 6, true);
        step("Browse Maps");
        action("Browse Maps...")->trigger();
        REQUIRE(muck.mapName() == name + ".map");
        step("Back to Your Game");
        muck.back()->trigger();
        wait(500);
        step("and Fallout 1 again");
        muck.window->openMapFile(fallout1.filePath("DATA/MAPS/SHADYE.edg").toStdString());
        REQUIRE(muck.mapName() == "shadye.map");
        useMap(view(), 6, true);
    }
    CAPTURE(muck.said.join(" | ").toStdString());
    CHECK(muck.said.isEmpty());
}

TEST_CASE("a Fallout 1 map copied into the project is the user's own", "[.games]") {
    const QString copy = env("GECKO_GAMES_COPY");
    if (env("GECKO_GAMES_OWN").isEmpty() || copy.isEmpty()) {
        SKIP("set GECKO_GAMES_OWN and GECKO_GAMES_COPY");
    }
    Driver muck;
    muck.window->openMapFile(copy.toStdString()); // the first map of the session
    CAPTURE(muck.said.join(" | ").toStdString());
    REQUIRE(muck.mapName() == QFileInfo(copy).fileName().toLower());
    CHECK_FALSE(muck.on("Fallout 1"));
    CHECK_FALSE(muck.back()->isVisible());
    CHECK(muck.missing() == 0); // the pieces it brought along are in the tools' overlay
    wait(1000);
    CHECK(isDrawn(muck.editor()->findChild<geck::SFMLWidget*>()));
    muck.shot("copied_map.png");
    useMap(muck.editor()->findChild<geck::SFMLWidget*>(), 12, true);

    const size_t objects = muck.editor()->getMap()->getMapFile().map_objects.at(0).size();
    REQUIRE(muck.editor()->saveMap({}));
    muck.window->openMapFile(copy.toStdString());
    CHECK(muck.editor()->getMap()->getMapFile().map_objects.at(0).size() == objects);
    CHECK(muck.missing() == 0);
    CHECK(muck.said.isEmpty());
}

TEST_CASE("Copy to My Project makes a Fallout 1 map the user's own", "[.games]") {
    const QString project = env("GECKO_GAMES_PROJECT");
    if (env("GECKO_GAMES_OWN").isEmpty() || env("GECKO_GAMES_TOOLS").isEmpty() || project.isEmpty()) {
        SKIP("set GECKO_GAMES_OWN, GECKO_GAMES_TOOLS and GECKO_GAMES_PROJECT");
    }
    const QDir maps(project + "/mod/data/maps");
    Driver muck;
    auto* copy = muck.window->findChild<QAction*>("copyToProject");
    auto* button = muck.window->findChild<QPushButton*>("copyToProjectButton");
    REQUIRE(copy != nullptr);
    REQUIRE(button != nullptr);
    CHECK_FALSE(copy->isVisible()); // nothing to copy on the user's own game
    CHECK(button->isHidden());

    muck.browse = [](geck::MapBrowserDialog& dialog) { pickMap(dialog, "Fallout 1", "shadye"); };
    muck.window->openMapFile((env("GECKO_GAMES_FO1") + "/MASTER.DAT").toStdString());
    REQUIRE(muck.mapName() == "shadye.map");
    CHECK(copy->isVisible());
    CHECK_FALSE(button->isHidden());
    const size_t objects = muck.editor()->getMap()->getMapFile().map_objects.at(0).size();
    muck.said.clear();

    SECTION("cancelled, nothing happens") {
        copy->trigger();
        CHECK(muck.said.size() == 1);
        CHECK(muck.on("Fallout 1"));
        CHECK_FALSE(maps.exists("SHADYE.MAP"));
    }

    SECTION("a name that won't do is asked for again") {
        muck.shot("copy_to_my_project.png");
        muck.names = { "much too long a name", "copied" };
        button->click();
        CAPTURE(muck.said.join(" | ").toStdString());
        REQUIRE(muck.said.size() == 3); // asked, asked again with the reason, and what was done
        CHECK(muck.said.at(1).contains("1 to 8 letters"));
        CHECK(muck.said.at(2).contains("COPIED.MAP is in your project"));
        CHECK(muck.said.at(2).contains("exit hexes lead to the world map"));
        REQUIRE(maps.exists("COPIED.MAP"));
        CHECK(muck.mapName() == "copied.map");
        CHECK_FALSE(muck.on("Fallout 1"));
        CHECK_FALSE(copy->isVisible());
        CHECK(button->isHidden());
        CHECK(muck.missing() == 0);
        CHECK(muck.editor()->getMap()->getMapFile().map_objects.at(0).size() == objects);
        wait(1000);
        CHECK(isDrawn(muck.editor()->findChild<geck::SFMLWidget*>()));
        muck.shot("copied_by_button.png");
    }
}
