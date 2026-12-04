"""La ventana de Spotlight: barra de búsqueda centrada y resultados por secciones.

Es una superficie layer-shell transparente de pantalla completa (capa OVERLAY,
teclado exclusivo): así un clic fuera del panel lo cierra, como en macOS. Solo
se dibuja el panel; el resto de la superficie es transparente.

Teclas: ↑/↓ eligen, Enter abre, Ctrl+Enter (⌘Enter con Toshy) muestra el
archivo en su carpeta, Ctrl+C copia el resultado de una cuenta, Esc borra la
búsqueda o cierra.
"""

import os
import time

from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell, Pango

from catadock.util import launch

from . import search

WIDTH = 680
TOP_FRACTION = 0.22       # el panel empieza a esta altura de la pantalla
LIST_W = 280
RESULTS_H = 380
DEBOUNCE_MS = 120

SECTIONS = {"best": "Mejor resultado", "calc": "Calculadora", "app": "Aplicaciones",
            "file": "Documentos", "folder": "Carpetas", "web": "Web"}


def _hide_launchpad():
    try:
        from catadock.util import hide_launchpad
        hide_launchpad()
    except ImportError:
        pass


class Row(Gtk.ListBoxRow):
    def __init__(self, result, section):
        super().__init__()
        self.result = result
        self.section = section
        box = Gtk.Box(spacing=8)
        box.get_style_context().add_class("spot-row")
        img = Gtk.Image.new_from_gicon(result.icon or Gio.ThemedIcon.new("text-x-generic"),
                                       Gtk.IconSize.MENU)
        img.set_pixel_size(18)
        label = Gtk.Label(label=result.title, xalign=0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        box.pack_start(img, False, False, 0)
        box.pack_start(label, True, True, 0)
        if result.kind in ("file", "folder"):
            sub = Gtk.Label(label=os.path.basename(result.subtitle) or "~", xalign=1)
            sub.get_style_context().add_class("dim")
            sub.set_ellipsize(Pango.EllipsizeMode.START)
            sub.set_max_width_chars(12)
            box.pack_end(sub, False, False, 0)
        self.add(box)


class Spotlight(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Spotlight")
        self.set_name("cataspot")
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "cataspot")
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.set_exclusive_zone(self, -1)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)

        self.apps = search.Apps()
        self.files = search.Files()
        self.query = ""
        self._debounce = None
        self._quick = []          # resultados inmediatos (calc + apps)
        self._file_results = []
        self._moved = False       # el usuario eligió otra fila con las flechas

        # Panel
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.panel.set_name("cataspot-panel")
        self.panel.set_size_request(WIDTH, -1)
        self.panel.set_halign(Gtk.Align.CENTER)
        self.panel.set_valign(Gtk.Align.START)

        top = Gtk.Box(spacing=10)
        top.get_style_context().add_class("searchrow")
        glass = Gtk.Image.new_from_icon_name("system-search-symbolic", Gtk.IconSize.DIALOG)
        glass.set_pixel_size(22)
        glass.get_style_context().add_class("glass")
        self.entry = Gtk.Entry()
        self.entry.set_name("cataspot-entry")
        self.entry.set_placeholder_text("Búsqueda en Spotlight")
        self.entry.set_has_frame(False)
        self.entry.connect("changed", self._on_changed)
        self.entry.connect("activate", lambda *_a: self.activate_selected())
        top.pack_start(glass, False, False, 0)
        top.pack_start(self.entry, True, True, 0)
        self.panel.pack_start(top, False, False, 0)

        # Resultados: lista a la izquierda, vista previa a la derecha.
        self.results_box = Gtk.Box()
        self.results_box.get_style_context().add_class("results")
        self.results_box.set_size_request(-1, RESULTS_H)
        self.results_box.set_no_show_all(True)

        self.listbox = Gtk.ListBox()
        self.listbox.set_name("cataspot-list")
        self.listbox.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.listbox.set_header_func(self._header)
        self.listbox.connect("row-selected", lambda *_a: self._preview())
        self.listbox.connect("row-activated", lambda *_a: self.activate_selected())
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_size_request(LIST_W, -1)
        scroll.add(self.listbox)
        self.scroll = scroll

        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)

        self.preview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.preview.set_name("cataspot-preview")
        self.pv_icon = Gtk.Image()
        self.pv_icon.set_pixel_size(128)
        self.pv_icon.set_margin_top(36)
        self.pv_title = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.pv_title.get_style_context().add_class("pv-title")
        self.pv_title.set_max_width_chars(28)
        self.pv_sub = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.pv_sub.get_style_context().add_class("dim")
        self.pv_sub.set_max_width_chars(36)
        self.pv_details = Gtk.Grid(column_spacing=8, row_spacing=3)
        self.pv_details.set_halign(Gtk.Align.CENTER)
        self.pv_details.set_margin_top(14)
        for w in (self.pv_icon, self.pv_title, self.pv_sub, self.pv_details):
            self.preview.pack_start(w, False, False, 0)

        self.results_box.pack_start(scroll, False, False, 0)
        self.results_box.pack_start(sep, False, False, 0)
        self.results_box.pack_start(self.preview, True, True, 0)
        for w in (scroll, sep, self.preview):
            w.show_all()
        self.panel.pack_start(self.results_box, True, True, 0)

        self.add(self.panel)
        self.connect("key-press-event", self._on_key)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._on_click)
        self.panel.show_all()

    # --- Mostrar / ocultar ------------------------------------------------
    def toggle(self):
        if self.get_visible():
            self.hide_spotlight()
        else:
            self.show_spotlight()

    def show_spotlight(self):
        _hide_launchpad()
        self._place()
        self.show()
        self.present()
        self.entry.grab_focus()
        self.entry.select_region(0, -1)    # como macOS: la última búsqueda, seleccionada

    def hide_spotlight(self):
        self.files.cancel()
        self.hide()

    def _place(self):
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitor(0)
        if mon is not None:
            self.panel.set_margin_top(int(mon.get_geometry().height * TOP_FRACTION))

    def _on_click(self, _w, event):
        if event.window != self.get_window():
            return False          # el clic cayó en un widget del panel
        a = self.panel.get_allocation()
        if not (a.x <= event.x <= a.x + a.width and a.y <= event.y <= a.y + a.height):
            self.hide_spotlight()
        return False

    # --- Búsqueda ---------------------------------------------------------
    def _on_changed(self, entry):
        self.query = entry.get_text().strip()
        q = search.fold(self.query)
        self.files.cancel()
        if self._debounce:
            GLib.source_remove(self._debounce)
            self._debounce = None
        self._file_results = []
        self._moved = False
        if not q:
            self._quick = []
            self._fill()
            return
        quick = []
        calc = search.calc_result(self.query)
        if calc:
            quick.append(calc)
        quick += self.apps.search(q)
        self._quick = quick
        self._fill()
        self._debounce = GLib.timeout_add(DEBOUNCE_MS, self._search_files, self.query, q)

    def _search_files(self, query, q):
        self._debounce = None

        def got(results):
            if query == self.query:
                self._file_results = results
                self._fill(keep_selection=True)

        self.files.search(query, q, got)
        return False

    def _ordered(self):
        """(sección, resultado) en el orden en que se muestran."""
        quick, files = list(self._quick), list(self._file_results)
        out = []
        best = None
        if quick and quick[0].kind == "calc":
            best = quick.pop(0)
        elif quick and quick[0].rank <= 1:
            best = quick.pop(0)
        elif files and files[0].rank == 0:
            best = files.pop(0)
        if best is not None:
            out.append(("best", best))
        for r in quick:
            out.append(("app", r))
        for kind in ("file", "folder"):
            out += [(kind, r) for r in files if r.kind == kind]
        if self.query:
            out.append(("web", search.web_result(self.query)))
        return out

    def _fill(self, keep_selection=False):
        prev = self._selected()
        prev_key = (prev.kind, str(prev.data)) if (prev and keep_selection and self._moved) else None
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        rows = [Row(r, sec) for sec, r in self._ordered()]
        for row in rows:
            self.listbox.add(row)
        self.listbox.show_all()
        if not self.query:
            self.results_box.hide()
            return
        self.results_box.show()
        target = rows[0] if rows else None
        if prev_key:
            for row in rows:
                if (row.result.kind, str(row.result.data)) == prev_key:
                    target = row
                    break
        if target is not None:
            self.listbox.select_row(target)
        self._preview()

    def _header(self, row, before):
        if before is None or before.section != row.section:
            label = Gtk.Label(label=SECTIONS[row.section], xalign=0)
            label.get_style_context().add_class("section")
            row.set_header(label)
        else:
            row.set_header(None)

    def _selected(self):
        row = self.listbox.get_selected_row()
        return row.result if row is not None else None

    def _move(self, delta):
        rows = self.listbox.get_children()
        if not rows:
            return
        cur = self.listbox.get_selected_row()
        i = rows.index(cur) if cur in rows else -1
        i = max(0, min(len(rows) - 1, i + delta))
        self._moved = True
        self.listbox.select_row(rows[i])
        adj = self.scroll.get_vadjustment()
        a = rows[i].get_allocation()
        if a.y < adj.get_value():
            adj.set_value(max(0, a.y - 22))
        elif a.y + a.height > adj.get_value() + adj.get_page_size():
            adj.set_value(a.y + a.height - adj.get_page_size())

    # --- Vista previa -----------------------------------------------------
    def _preview(self):
        r = self._selected()
        for child in self.pv_details.get_children():
            self.pv_details.remove(child)
        if r is None:
            self.pv_icon.clear()
            self.pv_title.set_text("")
            self.pv_sub.set_text("")
            return
        self.pv_icon.set_from_gicon(r.icon or Gio.ThemedIcon.new("text-x-generic"),
                                    Gtk.IconSize.DIALOG)
        self.pv_icon.set_pixel_size(128 if r.kind != "calc" else 64)
        title_ctx = self.pv_title.get_style_context()
        (title_ctx.add_class if r.kind == "calc" else title_ctx.remove_class)("big")
        self.pv_title.set_text(r.title if r.kind != "calc" else f"= {r.title}")
        if r.kind == "app":
            self.pv_sub.set_text(r.subtitle or "Aplicación")
        elif r.kind == "calc":
            self.pv_sub.set_text(f"{r.subtitle}\nEnter copia el resultado")
        elif r.kind == "web":
            self.pv_sub.set_text("Se abre en el navegador")
        else:
            self.pv_sub.set_text(r.subtitle)
            rows = [("Tipo", Gio.content_type_get_description(r.extra["type"]))]
            if r.kind == "file":
                rows.append(("Tamaño", GLib.format_size(r.extra["size"])))
            rows.append(("Modificado", time.strftime("%-d %b %Y, %H:%M",
                                                     time.localtime(r.extra["mtime"]))))
            for i, (k, v) in enumerate(rows):
                kl = Gtk.Label(label=k, xalign=1)
                kl.get_style_context().add_class("dim")
                vl = Gtk.Label(label=v, xalign=0)
                vl.set_ellipsize(Pango.EllipsizeMode.END)
                vl.set_max_width_chars(24)
                self.pv_details.attach(kl, 0, i, 1, 1)
                self.pv_details.attach(vl, 1, i, 1, 1)
            self.pv_details.show_all()

    # --- Acciones ---------------------------------------------------------
    def activate_selected(self, reveal=False):
        r = self._selected()
        if r is None:
            return
        ctx = Gdk.Display.get_default().get_app_launch_context()
        ok = True
        if r.kind == "app":
            ok = launch(r.data)
        elif r.kind == "calc":
            self._copy(r.data)
        elif r.kind in ("file", "folder"):
            if reveal:
                self._reveal(r.data)
            else:
                try:
                    Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(r.data).get_uri(), ctx)
                except GLib.Error as e:
                    print(f"cataspot: no pude abrir {r.data}: {e.message}")
                    ok = False
        elif r.kind == "web":
            try:
                Gio.AppInfo.launch_default_for_uri(r.data, ctx)
            except GLib.Error as e:
                print(f"cataspot: no pude abrir el navegador: {e.message}")
                ok = False
        if ok:
            self.hide_spotlight()

    def _copy(self, text):
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)

    def _reveal(self, path):
        """Muestra el archivo en el gestor de archivos (FileManager1), o abre su carpeta."""
        uri = Gio.File.new_for_path(path).get_uri()
        try:
            Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                "org.freedesktop.FileManager1", "ShowItems",
                GLib.Variant("(ass)", ([uri], "")), None, Gio.DBusCallFlags.NONE, 3000, None)
        except GLib.Error:
            parent = Gio.File.new_for_path(os.path.dirname(path)).get_uri()
            Gio.AppInfo.launch_default_for_uri(parent, None)

    def _on_key(self, _w, event):
        key = event.keyval
        ctrl = event.state & Gdk.ModifierType.CONTROL_MASK
        if key == Gdk.KEY_Escape:
            if self.entry.get_text():
                self.entry.set_text("")
            else:
                self.hide_spotlight()
            return True
        if key in (Gdk.KEY_Down, Gdk.KEY_Up):
            self._move(1 if key == Gdk.KEY_Down else -1)
            return True
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.activate_selected(reveal=bool(ctrl))
            return True
        if ctrl and key in (Gdk.KEY_c, Gdk.KEY_C) and not self.entry.get_selection_bounds():
            r = self._selected()
            if r is not None:
                self._copy(r.data if r.kind == "calc" else
                           r.data if r.kind in ("file", "folder") else r.title)
                return True
        return False
