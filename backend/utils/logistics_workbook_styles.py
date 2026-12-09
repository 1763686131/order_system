"""Apply template overrides to the workbook's existing cell styles."""

import copy
from xml.etree import ElementTree as ET


class LogisticsWorkbookStyles:
    def __init__(self, root):
        self.namespace = root.tag.split("}")[0] + "}"
        self.fonts = root.find(self.tag("fonts"))
        self.borders = root.find(self.tag("borders"))
        self.styles = root.find(self.tag("cellXfs"))
        self.style_cache = {}
        self.font_cache = {}
        self.border_cache = {}

    def tag(self, name):
        return self.namespace + name

    def child(self, parent, name):
        node = parent.find(self.tag(name))
        if node is None:
            node = ET.SubElement(parent, self.tag(name))
        return node

    @staticmethod
    def append(collection, element):
        index = str(len(collection))
        collection.append(element)
        collection.set("count", str(len(collection)))
        return index

    def font_id(self, base_id, name, size, bold):
        key = (base_id, name, size, bold)
        if key not in self.font_cache:
            font = copy.deepcopy(self.fonts[int(base_id)])
            if name:
                self.child(font, "name").set("val", name)
                scheme = font.find(self.tag("scheme"))
                if scheme is not None:
                    font.remove(scheme)
            if size is not None:
                self.child(font, "sz").set("val", str(size))
            if bold is not None:
                self.child(font, "b").set("val", "1" if bold else "0")
            self.font_cache[key] = self.append(self.fonts, font)
        return self.font_cache[key]

    def border_id(self, rule):
        if rule not in self.border_cache:
            border = ET.Element(self.tag("border"))
            for side in ("left", "right", "top", "bottom", "diagonal"):
                attrs = {"style": "thin"} if rule == "thin" and side != "diagonal" else {}
                ET.SubElement(border, self.tag(side), attrs)
            self.border_cache[rule] = self.append(self.borders, border)
        return self.border_cache[rule]

    def cell_style(self, base_id, overrides):
        if not overrides:
            return base_id
        key = (base_id, tuple(sorted(overrides.items())))
        if key not in self.style_cache:
            style = copy.deepcopy(self.styles[int(base_id)])
            font = overrides.get("font"), overrides.get("size"), overrides.get("bold")
            if any(value is not None for value in font):
                style.set("fontId", self.font_id(style.get("fontId", "0"), *font))
                style.set("applyFont", "1")

            if "border" in overrides:
                style.set("borderId", self.border_id(overrides["border"]))
                style.set("applyBorder", "1")

            if "align" in overrides:
                alignment = style.find(self.tag("alignment"))
                if alignment is None:
                    alignment = ET.Element(self.tag("alignment"))
                    style.insert(0, alignment)
                alignment.set("horizontal", overrides["align"])
                style.set("applyAlignment", "1")

            self.style_cache[key] = self.append(self.styles, style)
        return self.style_cache[key]
