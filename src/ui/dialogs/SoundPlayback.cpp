#include "SoundPlayback.h"

#include <QDir>
#include <QProcess>
#include <QtGlobal>

#ifdef Q_OS_WIN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <mmsystem.h>
#pragma comment(lib, "winmm.lib")
#endif

namespace geck::sound {

void play(const QString& wav) {
    if (qEnvironmentVariable("QT_QPA_PLATFORM") == "offscreen") {
        return;
    }
#ifdef Q_OS_WIN
    const QString native = QDir::toNativeSeparators(wav);
    PlaySoundW(reinterpret_cast<LPCWSTR>(native.utf16()), nullptr, SND_FILENAME | SND_ASYNC | SND_NODEFAULT);
#elif defined(Q_OS_MACOS)
    QProcess::startDetached("afplay", { wav });
#else
    QProcess::startDetached("aplay", { "-q", wav });
#endif
}

void stop() {
#ifdef Q_OS_WIN
    PlaySoundW(nullptr, nullptr, 0);
#endif
}

} // namespace geck::sound
