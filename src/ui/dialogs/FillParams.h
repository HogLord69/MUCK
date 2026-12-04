#pragma once

#include <QString>
#include <QStringList>

#include <vector>

namespace geck {

/// One control a fill script asks the Fill dialog for, declared in a comment line of the script:
///
///     -- param: key | Label | min | max | default      a slider (whole numbers)
///     -- choice: key | Label | First; Second; Third    a list; the first is the default
///
/// The dialog shows each as a control and hands its value to the script as args[key] (a string; a slider's
/// value as a number), so moving it re-runs the live preview. Lines that don't parse are left out.
struct FillParam {
    enum class Kind {
        Slider,
        Choice,
    };
    Kind kind = Kind::Slider;
    QString key;
    QString label;
    int minimum = 0;
    int maximum = 100;
    int value = 0;       ///< a slider's default
    QStringList choices; ///< a choice's options, the first the default
};

/// Every `-- param:` and `-- choice:` line of a script, in the order they appear.
std::vector<FillParam> parseFillParams(const QString& source);

} // namespace geck
