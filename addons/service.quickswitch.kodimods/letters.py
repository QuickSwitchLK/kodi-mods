# -*- coding: utf-8 -*-
"""
The letter strip: # and A to Z while you skip by letter, with the current one lit up.
The skin only shows its scroll bar then. The letters go in the same place, so nothing else moves.

It changes Includes_Views.xml, which Wall Poster with Text changes as well, so it works on whichever version of that file is in use.
"""
FILE = "1080i/Includes_Views.xml"
MARK = "<!-- Kodi Mods: letter strip -->"
LETTERS = ["#"] + [chr(c) for c in range(65, 91)]
SKIPPING = "$EXP[Exp_IsAlphabetStrip]"
# down the right: the scroll bar is centred 40 from the edge and 560 high
DOWN_W, DOWN_H = 24, 560
# along the bottom
ALONG_W, ALONG_H = 46, 40


def is_letter(c):
    if c == "#":  # numbers, symbols and anything that isn't A to Z
        return "![{}]".format(" | ".join(is_letter(x) for x in LETTERS[1:]))
    return "String.IsEqual(ListItem.SortLetter,{})".format(c)


def label(c, w, h, font, colour, visible):
    return ("<control type=\"label\"><width>{}</width><height>{}</height><font>{}</font><label>{}</label><textcolor>{}</textcolor>"
            "<align>center</align><aligny>center</aligny><visible>{}</visible></control>").format(w, h, font, c, colour, visible)


def strip(down):
    out = []
    for i, c in enumerate(LETTERS):
        if down:
            place, w, h = "<top>{}</top>".format(round(i * DOWN_H / 27)), DOWN_W, round(DOWN_H / 27)
        else:
            place, w, h = "<left>{}</left>".format(i * ALONG_W), ALONG_W, ALONG_H
        now = is_letter(c)
        out.append("<control type=\"group\">{}<width>{}</width><height>{}</height>{}{}</control>".format(
            place, w, h,
            label(c, w, h, "font_tiny" if down else "font_main", "main_fg_70", "![{}]".format(now)),  # the colour of the titles
            label(c, w, h, "font_mini_bold" if down else "font_main_bold", "$VAR[ColorHighlight]", now)))
    return "\n".join(out)


def add(data):
    """Includes_Views.xml with the letters in it."""
    text = data.decode("utf-8").replace("\r\n", "\n")

    def swap(old, new):
        if text.count(old) != 1:
            raise ValueError("Includes_Views.xml isn't as expected")
        return text.replace(old, new)

    along = ("{}\n<control type=\"group\"><centerleft>50%</centerleft><width>{}</width><centertop>50%</centertop><height>{}</height>"
             "<visible>Control.HasFocus(610) + {}</visible>\n{}\n</control>").format(MARK, ALONG_W * 27, ALONG_H, SKIPPING, strip(False))
    down = ("{}\n<control type=\"group\"><centerright>40</centerright><width>{}</width><bottom>view_top</bottom><height>{}</height>"
            "<visible>Control.HasFocus(611) + {}</visible>\n{}\n</control>").format(MARK, DOWN_W, DOWN_H, SKIPPING, strip(True))
    before = '<control type="group">\n                <!-- <left>view_poster_itemlayout_w</left>'
    text = swap(before, along + "\n            " + before)
    bar = '<visible allowhiddenfocus="true">Control.HasFocus({}) | {}</visible>'
    for own, skip in (("60", "610"), ("$PARAM[id]", "611")):  # the scroll bar makes way for the letters
        text = swap(bar.format(own, "Control.HasFocus({})".format(skip)),
                    bar.format(own, "[Control.HasFocus({}) + !{}]".format(skip, SKIPPING)))
    start = text.index('<control type="group">', text.index('<include name="View_Furniture_Edges">'))
    return (text[:start] + down + "\n        " + text[start:]).encode("utf-8")
