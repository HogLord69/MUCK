#include "GuardedApplication.h"

#include <QDateTime>
#include <QMessageBox>
#include <QTimer>

#include <spdlog/spdlog.h>

#include <exception>
#include <new>

namespace geck {

namespace {
    constexpr qint64 WARN_EVERY_MS = 60000;
}

GuardedApplication::GuardedApplication(int& argc, char** argv)
    : QApplication(argc, argv) {
}

bool GuardedApplication::guard(const std::function<bool()>& handler, QString* problem) {
    try {
        return handler();
    } catch (const std::bad_alloc&) {
        *problem = QStringLiteral("out of memory");
    } catch (const std::exception& e) {
        *problem = QString::fromUtf8(e.what());
    } catch (...) {
        *problem = QStringLiteral("an unknown error");
    }
    return false;
}

QString GuardedApplication::warningFor(const QString& problem) {
    if (problem == QLatin1String("out of memory")) {
        return QStringLiteral("M.U.C.K. could not get the memory it needed just now: the computer is nearly out of it "
                              "(another program is using most of it).\n\nM.U.C.K. is still running. Save your map now, "
                              "then close other programs or wait for them to finish.");
    }
    return QStringLiteral("Something went wrong inside M.U.C.K. just now:\n\n%1\n\nM.U.C.K. is still running, but save "
                          "your map under a new name before going on.")
        .arg(problem);
}

bool GuardedApplication::notify(QObject* receiver, QEvent* event) {
    QString problem;
    const bool handled = guard([&]() { return QApplication::notify(receiver, event); }, &problem);
    if (!problem.isEmpty()) {
        report(problem);
    }
    return handled;
}

void GuardedApplication::report(const QString& problem) {
    try {
        spdlog::error("An event handler threw: {}", problem.toStdString());
    } catch (...) { // logging allocates too
    }
    const qint64 now = QDateTime::currentMSecsSinceEpoch();
    if (_warningQueued || now - _lastWarned < WARN_EVERY_MS) {
        return;
    }
    _warningQueued = true;
    _lastWarned = now;
    // not from inside the event that failed: once the event loop is idle again
    QTimer::singleShot(0, this, [this, problem]() {
        _warningQueued = false;
        QString ignored;
        guard([&]() {
            QMessageBox::warning(activeWindow(), QStringLiteral("M.U.C.K."), warningFor(problem));
            return true;
        },
            &ignored);
    });
}

} // namespace geck
