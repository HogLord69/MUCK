#pragma once

#include <QApplication>
#include <QString>

#include <functional>

namespace geck {

/**
 * QApplication that survives a C++ exception thrown inside an event handler.
 *
 * Qt does not let exceptions cross its event loop: one that escapes a handler ends in std::terminate, and the
 * editor is gone with whatever was not saved. That happened when another program had taken all the memory Windows
 * could promise: the allocation for the next frame failed (std::bad_alloc) in a paint event, and gecko died in the
 * middle of someone's work. notify() is the one place every event passes through, so the exception is caught
 * there: it is logged, the event counts as not handled, and a warning is shown once things are quiet again
 * (never from inside the failed event, and not more than once a minute).
 */
class GuardedApplication : public QApplication {
public:
    GuardedApplication(int& argc, char** argv);

    bool notify(QObject* receiver, QEvent* event) override;

    /// Runs @p handler; an exception out of it is caught and described in @p problem ("out of memory", or
    /// what() of the exception). Returns the handler's answer, or false when it threw.
    static bool guard(const std::function<bool()>& handler, QString* problem);

    /// What the person is told for @p problem.
    static QString warningFor(const QString& problem);

private:
    void report(const QString& problem);

    qint64 _lastWarned = 0; ///< ms since epoch
    bool _warningQueued = false;
};

} // namespace geck
