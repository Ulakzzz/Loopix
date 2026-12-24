import sys

from PySide6.QtCore import QLocale
from PySide6.QtWidgets import QApplication

from macroloop import APP_NAME
from macroloop.ui import theme
from macroloop.ui.window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    QLocale.setDefault(QLocale(QLocale.Portuguese, QLocale.Brazil))
    theme.apply(app)
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1:
        window.open_path(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
