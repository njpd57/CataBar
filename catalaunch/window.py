"""La ventana del Launchpad: una superficie layer-shell de pantalla completa.

Capa TOP, anclada a los cuatro bordes y sin respetar zonas exclusivas, así que
tapa la barra. CataDock está en la capa OVERLAY y queda visible encima, como el
Dock sobre el Launchpad de macOS.
"""

from gi.repository import Gdk, Gtk, GtkLayerShell, PangoCairo

from .grid import Grid


class Launchpad(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Launchpad")
        self.set_name("catalaunch")
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_namespace(self, "catalaunch")
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.set_exclusive_zone(self, -1)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)

        self.grid = Grid(on_close=self.hide_launchpad, on_folder=self._on_folder)
        self.grid.connect("size-allocate", self._on_size)
        self.grid.connect("draw", self._sync_opacity)

        self.search = Gtk.Entry()
        self.search.set_name("catalaunch-search")
        self.search.get_style_context().add_class("empty")
        self.search.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY,
                                            "edit-find-symbolic")
        self.search.set_alignment(0.5)
        self.search.set_halign(Gtk.Align.CENTER)
        self.search.set_valign(Gtk.Align.START)
        self.search.connect("changed", self._on_search)
        # GTK esconde el placeholder con el foco y deja el cursor en el medio:
        # vacío, se dibuja «Buscar» centrado y el cursor se oculta (como en Mac).
        self.search.connect_after("draw", self._draw_placeholder)

        self.folder = Gtk.Entry()
        self.folder.set_name("catalaunch-folder")
        self.folder.set_alignment(0.5)
        self.folder.set_halign(Gtk.Align.START)
        self.folder.set_valign(Gtk.Align.START)
        self.folder.set_no_show_all(True)
        self.folder.connect("changed", lambda e: self.grid.rename_folder(e.get_text()))
        self.folder.connect("activate", lambda *_a: self.search.grab_focus())

        overlay = Gtk.Overlay()
        overlay.add(self.grid)
        overlay.add_overlay(self.search)
        overlay.add_overlay(self.folder)
        self.add(overlay)
        self.connect("key-press-event", self._on_key)

    # --- Mostrar / ocultar ------------------------------------------------
    @property
    def shown(self):
        return self.get_visible() and self.grid.appear_target > 0

    def toggle(self):
        if self.shown:
            self.hide_launchpad()
        else:
            self.show_launchpad()

    def show_launchpad(self):
        if self.shown:
            return
        if not self.get_visible():
            self.grid.reset()
            self.search.set_text("")
            self.show_all()
        self.search.grab_focus()
        self.grid.appear_to(1.0)

    def hide_launchpad(self):
        if not self.shown:
            return
        if self.grid.drag is not None:
            self.grid.cancel_drag()
        self.grid.close_folder()
        self.grid.appear_to(0.0, then=self._finish_hide)

    def _finish_hide(self):
        self.hide()
        self.search.set_text("")

    # --- Widgets ----------------------------------------------------------
    def _on_size(self, _w, alloc):
        self.search.set_margin_top(max(24, int(alloc.height * 0.045)))

    def _sync_opacity(self, *_a):
        t = self.grid.appear
        self.search.set_opacity(t * (1 - 0.7 * self.grid.folder_t))
        self.folder.set_opacity(t)
        return False

    @staticmethod
    def _draw_placeholder(entry, cr):
        if entry.get_text():
            return False
        layout = entry.create_pango_layout("Buscar")
        w, h = layout.get_pixel_size()
        alloc = entry.get_allocation()
        cr.set_source_rgba(1, 1, 1, 0.6)
        cr.move_to((alloc.width - w) / 2 + 8, (alloc.height - h) / 2)
        PangoCairo.show_layout(cr, layout)
        return False

    def _on_search(self, entry):
        text = entry.get_text()
        ctx = entry.get_style_context()
        (ctx.remove_class if text else ctx.add_class)("empty")
        entry.queue_draw()
        entry.set_alignment(0.5 if not text else 0.0)
        self.grid.set_query(text)

    def _on_folder(self, folder):
        if folder is None:
            self.folder.hide()
            self.search.grab_focus()
            return
        self.folder.set_text(folder.name)
        x, y, w, h = self.grid.title_rect()
        self.folder.set_margin_start(x + w // 4)
        self.folder.set_margin_top(y)
        self.folder.set_size_request(w // 2, h)
        self.folder.show()

    # --- Teclado ----------------------------------------------------------
    def _on_key(self, _w, event):
        key = Gdk.keyval_name(event.keyval) or ""
        grid = self.grid
        if self.get_focus() is self.folder:
            if key in ("Escape", "Return", "KP_Enter"):
                self.search.grab_focus()
                return True
            return False
        if key == "Escape":
            if grid.drag is not None:
                grid.cancel_drag()
            elif grid.jiggle:
                grid.set_jiggle(False)
            elif grid.open_folder is not None:
                grid.close_folder()
            elif self.search.get_text():
                self.search.set_text("")
            else:
                self.hide_launchpad()
            return True
        if key in ("Return", "KP_Enter"):
            if grid.jiggle:
                grid.set_jiggle(False)
                return True
            grid.activate_selection()
            return True
        steps = {"Left": -1, "Right": 1, "Up": -7, "Down": 7}
        if key in steps:
            if grid.query:
                grid.move_selection(steps[key])
            elif key in ("Left", "Right"):
                grid.page_step(steps[key])
            return True
        if key in ("Page_Up", "Page_Down"):
            grid.page_step(-1 if key == "Page_Up" else 1)
            return True
        if key in ("Tab", "ISO_Left_Tab"):
            return True
        return False
