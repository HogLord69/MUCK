#pragma once

#include <QDialog>
#include <QImage>
#include <QString>

class QCheckBox;
class QLabel;
class QPushButton;
class QTabWidget;

namespace geck {

class HeadFramingWidget;
class HeadLookWidget;
class HeadMoveWidget;
class HeadTeethWidget;
class ModToolsRunner;
struct ModToolResult;

/**
 * A talking head the mod has already, set to size in the dialogue window, its glasses or patch held still, its teeth set
 * behind its lips, its skin turned to clay and its eyes coloured, and rendered again so (the dialogue editor's Adjust Head... beside it). Only a head made with Make Talking Head can be: it is
 * rendered from its 3D model, which the mod's tools find in the folder it was made in (gecko_assets.py head-open,
 * head-resize). Its number, its voiced lines and the conversations that use it stay as they are, and its old files are
 * kept.
 */
class HeadFramingDialog : public QDialog {
    Q_OBJECT

public:
    HeadFramingDialog(ModToolsRunner* runner, const QString& head, const QImage& screen, const QImage& backdrop,
        QWidget* parent = nullptr);

    [[nodiscard]] HeadFramingWidget* framing() const { return _framing; }
    [[nodiscard]] HeadTeethWidget* teeth() const { return _teeth; }
    [[nodiscard]] HeadLookWidget* look() const { return _look; }
    [[nodiscard]] HeadMoveWidget* moves() const { return _move; }
    /// The head was rendered again: whoever shows it has to read it anew.
    [[nodiscard]] bool rendered() const { return _rendered; }
    void render();

signals:
    void headRendered();

protected:
    void reject() override;

private:
    void showOpened(const ModToolResult& result);
    void askMouth(const QString& teeth);
    void askLook(const QStringList& look);
    void askMoves(const QStringList& move);
    void updateButtons();
    /// The size, the moves, the teeth and the look as they are set now, as text.
    [[nodiscard]] QString asSet() const;
    void setInfo(const QString& text, bool error = false);

    ModToolsRunner* _runner;
    QString _head;
    QString _work;
    QString _madeAs; ///< how its files are set now, as text (empty: rendered before its teeth or its moves could be)
    bool _hasTeeth = true;
    bool _busy = true;
    bool _rendered = false;
    QTabWidget* _tabs = nullptr;
    HeadFramingWidget* _framing = nullptr;
    HeadTeethWidget* _teeth = nullptr;
    HeadLookWidget* _look = nullptr;
    HeadMoveWidget* _move = nullptr;
    QLabel* _infoLabel = nullptr;
    QCheckBox* _gesturesCheck = nullptr;
    QPushButton* _renderButton = nullptr;
    QPushButton* _closeButton = nullptr;
};

} // namespace geck
