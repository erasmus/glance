import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// A bar button that opens Glance, so no key binding is needed.
BarWidget {
  id: root
  moduleName: "erasmus.glance"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "\u{F056E}"
    tooltipText: strings.t("bar.tooltip")
    onPressed: function() { root.bar.run("omarchy-shell shell toggle erasmus.glance") }
  }
}
