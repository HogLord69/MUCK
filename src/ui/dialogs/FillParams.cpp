#include "ui/dialogs/FillParams.h"

#include <QRegularExpression>

#include <algorithm>

namespace geck {

std::vector<FillParam> parseFillParams(const QString& source) {
    std::vector<FillParam> out;
    static const QRegularExpression line(QStringLiteral("^\\s*--\\s*(param|choice)\\s*:(.*)$"),
        QRegularExpression::CaseInsensitiveOption);
    static const QRegularExpression keyRe(QStringLiteral("^[A-Za-z_][A-Za-z0-9_]*$"));
    for (const QString& raw : source.split(QLatin1Char('\n'))) {
        const auto match = line.match(raw);
        if (!match.hasMatch()) {
            continue;
        }
        QStringList fields = match.captured(2).split(QLatin1Char('|'));
        for (QString& field : fields) {
            field = field.trimmed();
        }
        FillParam param;
        const bool slider = match.captured(1).compare(QStringLiteral("param"), Qt::CaseInsensitive) == 0;
        if (fields.size() < 3 || !keyRe.match(fields[0]).hasMatch() || fields[1].isEmpty()) {
            continue;
        }
        param.key = fields[0];
        param.label = fields[1];
        if (slider) {
            if (fields.size() < 5) {
                continue;
            }
            bool okMin = false;
            bool okMax = false;
            bool okValue = false;
            param.kind = FillParam::Kind::Slider;
            param.minimum = fields[2].toInt(&okMin);
            param.maximum = fields[3].toInt(&okMax);
            param.value = fields[4].toInt(&okValue);
            if (!okMin || !okMax || !okValue || param.minimum > param.maximum) {
                continue;
            }
            param.value = std::clamp(param.value, param.minimum, param.maximum);
        } else {
            param.kind = FillParam::Kind::Choice;
            for (const QString& choice : fields[2].split(QLatin1Char(';'))) {
                if (!choice.trimmed().isEmpty()) {
                    param.choices << choice.trimmed();
                }
            }
            if (param.choices.isEmpty()) {
                continue;
            }
        }
        // a key declared twice keeps its first declaration
        if (std::none_of(out.begin(), out.end(), [&param](const FillParam& p) { return p.key == param.key; })) {
            out.push_back(param);
        }
    }
    return out;
}

} // namespace geck
