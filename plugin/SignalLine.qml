import QtQuick
import qs.Commons
import qs.Commons as Commons
import "Board.js" as Board

// The signal items of a project (look.md section 7) on one line: priority labels, issues,
// PRs, worktrees, uncommitted or clean, inbox, and "(gh 2h old)" after the GitHub items.
// Items that do not fit `room` are dropped by rank, never cut. Used by the tile's bottom
// line and the detail views' heads.
Item {
  id: root

  property var projectSignals: ({})
  property var ui: ({})
  property var strings: null
  property real nowMs: 0
  property int numberSize: 12
  property int wordSize: 12
  property int gap: 12
  // The width the kept items may take.
  property real room: 0
  // A last, first-dropped item in dimmed words ("active 2h ago"), or "".
  property string trailing: ""

  implicitWidth: line.implicitWidth
  implicitHeight: line.implicitHeight
  baselineOffset: Math.round(numMetrics.ascent)

  FontMetrics { id: numMetrics; font.family: Style.font.family; font.pixelSize: root.numberSize; font.weight: Font.Bold }
  FontMetrics { id: wordMetrics; font.family: Style.font.family; font.pixelSize: root.wordSize }

  function age(iso) {
    var a = Board.ageText(iso, root.nowMs)
    if (!a.key || !root.strings) return ""
    if (a.key === "age.now") return root.strings.t("age.now")
    return root.strings.tn(a.key, a.n).arg(Commons.I18n.formatNumber(a.n))
  }

  function cleanItem() {
    return { template: root.strings ? root.strings.t("signal.clean") : "", number: "", extra: "",
             numColor: root.ui.green, wordColor: root.ui.green, weight: Font.Bold, drop: 0 }
  }

  readonly property var items: {
    var items = []
    var sig = root.projectSignals || {}
    var gh = sig.github || null
    var git = sig.git || null
    var old = !!(gh && gh.old)
    var t = function(key) { return root.strings ? root.strings.t(key) : key }
    var tn = function(key, n) { return root.strings ? root.strings.tn(key, n) : key }
    var num = function(n) { return Commons.I18n.formatNumber(n) }
    var parts = Board.signalParts(sig)
    var firstLabel = true
    var lastGh = -1
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i]
      var it = { template: "", number: "", extra: "", numColor: root.ui.brightFg, wordColor: root.ui.darkFg,
                 weight: Font.Bold, drop: 0 }
      if (p.key === "signal.label") {
        it.template = t("signal.label"); it.number = num(p.n); it.extra = p.label
        it.numColor = old ? root.ui.darkFg : (firstLabel ? root.ui.danger : root.ui.brightFg)
        it.weight = old ? Font.Normal : Font.Bold
        firstLabel = false
        lastGh = items.length
      } else if (p.key === "signal.issues" || p.key === "signal.prs" || p.key === "signal.worktrees") {
        it.template = tn(p.key, p.n); it.number = num(p.n)
        it.drop = p.key === "signal.issues" ? 4 : p.key === "signal.prs" ? 3 : 2
        if (p.key !== "signal.worktrees") {
          if (old) { it.numColor = root.ui.darkFg; it.weight = Font.Normal }
          lastGh = items.length
        }
      } else if (p.key === "signal.uncommitted") {
        it.template = t("signal.uncommitted"); it.wordColor = root.ui.stale
      } else if (p.key === "signal.inbox") {
        it.template = tn("signal.inbox", p.n); it.number = num(p.n)
        it.numColor = root.ui.stale; it.wordColor = root.ui.stale
      } else {
        continue
      }
      if (p.key === "signal.inbox" && git && !git.dirty) items.push(root.cleanItem())
      items.push(it)
    }
    // "✓ clean" sits where "uncommitted" would: after the counts, before the inbox.
    if (git && !git.dirty && !(sig.wiki && sig.wiki.inbox > 0)) items.push(root.cleanItem())
    if (old && lastGh >= 0) {
      // "(gh 2h old)": the age is filled in here, so the phrase has no number part.
      var fetchedAge = Board.ageText(gh.fetched, root.nowMs)
      var oldText = fetchedAge.key && fetchedAge.key !== "age.now"
        ? t("signal.ghOld").arg(root.age(gh.fetched)) : t("signal.ghOldUnknown")
      items.splice(lastGh + 1, 0, { template: oldText, number: "", extra: "", numColor: root.ui.darkFg,
                                    wordColor: root.ui.darkFg, weight: Font.Normal, drop: 1 })
    }
    if (root.trailing !== "")
      items.push({ template: root.trailing, number: "", extra: "", numColor: root.ui.darkFg, wordColor: root.ui.darkFg,
                   weight: Font.Normal, drop: 1 })
    return items
  }

  // Every item in words, whatever fits, for screen readers.
  readonly property string spoken: root.items.map(function(it) {
    return it.template.split("%1").join(it.number).split("%2").join(it.extra)
  }).join(", ")

  readonly property var kept: {
    var size = numMetrics.font.pixelSize + wordMetrics.font.pixelSize  // re-measure when sizes change
    var widths = []
    for (var i = 0; i < items.length; i++) {
      var it = items[i]
      var pieces = it.template.split("%1")
      var words = pieces.join("").split("%2").join(it.extra)
      widths.push(numMetrics.advanceWidth(pieces.length > 1 ? it.number : "") + wordMetrics.advanceWidth(words))
    }
    var keep = Board.keepSignals(items, widths, root.gap, root.room)
    var out = []
    for (var k = 0; k < keep.length; k++) out.push(items[keep[k]])
    return out
  }

  Row {
    id: line
    spacing: root.gap
    Repeater {
      model: root.kept
      delegate: Phrase {
        required property var modelData
        template: modelData.template
        number: modelData.number
        extra: modelData.extra
        numberSize: root.numberSize
        wordSize: root.wordSize
        numberColor: modelData.numColor
        wordColor: modelData.wordColor
        numberWeight: modelData.weight
      }
    }
  }
}
