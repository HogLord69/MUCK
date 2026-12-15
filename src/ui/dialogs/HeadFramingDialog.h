#pragma once

#include <QDialog>
#include <QImage>
#include <QString>

class QLabel;
class QPushButton;

namespace geck {

class HeadFramingWidget;
class ModToolsRunner;
struct ModToolResult;

/**
 * A talking head the mod has already, set to size in the dialogue window and rendered again at that size (the dialogue
 * editor's Size and Place... beside its Head). Only a head made with Make Talking Head can be: it is rendered from its
 * 3D model, which the mod's tools find in the folder it was made in (gecko_assets.py head-open, head-resize). Its
 * number, its voiced lines and the conversations that use it stay as they are, and its old files are kept.
 */
class HeadFramingDialog : public QDialog {
    Q_OBJECT

public:
    HeadFramingDialog(ModToolsRunner* runner, const QString& head, const QImage& screen, const QImage& backdrop,
        QWidget* parent = nullptr);

    [[nodiscard]] HeadFramingWidget* framing() const { return _framing; }
    /// The head was rendered again: whoever shows it has to read it anew.
    [[nodiscard]] bool rendered() const { return _rendered; }
    void render();

signals:
    void headRendered();

protected:
    void reject() override;

private:
    void showOpened(const ModToolResult& result);
    void updateButtons();
    void setInfo(const QString& text, bool error = false);

    ModToolsRunner* _runner;
    QString _head;
    QString _madeAs; ///< the framing its files have now, as text
    bool _busy = true;
    bool _rendered = false;
    HeadFramingWidget* _framing = nullptr;
    QLabel* _infoLabel = nullptr;
    QPushButton* _renderButton = nullptr;
    QPushButton* _closeButton = nullptr;
};

} // namespace geck
