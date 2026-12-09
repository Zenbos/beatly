"""Tk desktop UI. All network and conversion work runs outside the UI thread."""
import csv
from pathlib import Path
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from descargador.sources import safe_error
from .core import Library, Downloader, FORMATS, VERSION, MAX_SONG, clock, data_directory, destination, folder_name
from .lists import read_list, text_entries

import tkinter.font as tkfont

# Brand palette (Logo y versiones): Noche, Azul violeta, Violeta, Lila.
NOCHE, AZUL, VIOLETA, LILA = '#15123A', '#5B4CF0', '#8B7CFF', '#B3A9FF'
# UI tones derived from Noche, so everything stays inside the brand family.
BG = '#100E2C'          # window, a touch deeper than Noche
PANEL = NOCHE           # cards
RAISED = '#221D5A'      # secondary buttons, table header
RAISED_HOVER = '#2E2780'
FIELD = '#0C0A24'       # inputs
BORDER = '#2A2468'
TEXT = '#F4F2FF'
MUTED = '#A49DD6'
DISABLED_BG, DISABLED_FG = '#1A1645', '#5D5794'
SUCCESS, DANGER, WARNING = '#7FE0B0', '#FF93A8', '#FFC98A'
PURPLE = VIOLETA  # kept for backwards compatibility
FONT_FILES = ('Light', 'Regular', 'Medium', 'Bold')
STATES = {'pending': 'Pendiente', 'reviewing': 'Revisando playlist', 'downloading': 'Descargando',
          'converting': 'Convirtiendo', 'downloaded': 'Descargada', 'exists': 'Ya descargada',
          'failed': 'Error · puedes reintentar', 'stopped': 'Detenida',
          'discarded': 'Descartada · 4 min o más'}


def asset_root():
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1])) / 'assets'


def load_brand_fonts(root):
    """Register the bundled Space Grotesk for this process only; fall back to Segoe UI."""
    if os.name == 'nt':
        try:
            import ctypes
            for weight in FONT_FILES:
                path = asset_root() / 'fonts' / f'SpaceGrotesk-{weight}.ttf'
                if path.is_file():
                    ctypes.windll.gdi32.AddFontResourceExW(str(path), 0x10, 0)  # FR_PRIVATE
        except Exception:
            pass
    families = set(tkfont.families(root))
    if 'Space Grotesk' in families:
        medium = 'Space Grotesk Medium' if 'Space Grotesk Medium' in families else 'Space Grotesk'
        return 'Space Grotesk', medium
    return 'Segoe UI', 'Segoe UI Semibold'


class Application:
    def __init__(self, root, library=None, files=()):
        self.root = root
        self.library = library or Library(data_directory())
        self.events = queue.Queue()
        self.downloader = Downloader(self.library, lambda *args: self.events.put(args))
        self.thread = None
        self.busy = False
        self.closing = False
        self.buttons = []
        self.signature = None
        preferences = self.library.data['preferences']
        self.folder = tk.StringVar(value=preferences.get('folder', str(Path.home() / 'Downloads' / 'Beatly')))
        self.format = tk.StringVar(value=preferences.get('format', 'MP3'))
        self.normalize = tk.BooleanVar(value=preferences.get('normalize', True))
        self.status = tk.StringVar(value='Carga una lista, pega enlaces o busca canciones para comenzar.')
        self.folder_name = tk.StringVar(value=preferences.get('folder_name', ''))
        self.target_hint = tk.StringVar()
        self.percent = tk.StringVar(value='0 %')
        self.current = None
        self.count = tk.StringVar()
        self.query = tk.StringVar()
        self.folder.trace_add('write', self.update_target)
        self.folder_name.trace_add('write', self.update_target)
        self.build()
        self.refresh()
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self.root.after(150, self.poll)
        if files:
            self.root.after(250, lambda: self.load_files(files))

    def button(self, parent, text, command, primary=False):
        button = ttk.Button(parent, text=text, command=command, style='Primary.TButton' if primary else 'TButton',
                            cursor='hand2')
        self.buttons.append(button)
        return button

    def small_button(self, parent, text, command):
        button = self.button(parent, text, command)
        button.configure(style='Small.TButton')
        return button

    def card(self, parent, padding=18):
        return ttk.Frame(parent, style='Card.TFrame', padding=padding)

    def section(self, parent, text, top=18):
        ttk.Label(parent, text=text, style='Section.TLabel').pack(anchor='w', pady=(top, 8))

    def image(self, name):
        if name not in self.images:
            self.images[name] = tk.PhotoImage(file=str(asset_root() / 'beatly' / 'ui' / f'{name}.png'))
        return self.images[name]

    def rounded_element(self, style, element, base, states=(), border=12, **options):
        specs = [(*spec[:-1], self.image(spec[-1])) for spec in states]
        options.setdefault('padding', 0)
        style.element_create(element, 'image', self.image(base), *specs, border=border, sticky='nsew', **options)

    def style(self):
        family, medium = load_brand_fonts(self.root)
        self.images = {}
        self.fonts = {
            'body': (family, 10), 'small': (family, 9), 'label': (medium, 10), 'section': (medium, 9),
            'title': (family, 11), 'heading': (medium, 9), 'display': (family, 22, 'bold'),
            'search': (family, 11)}
        for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont'):
            try:
                tkfont.nametofont(name).configure(family=family, size=10)
            except tk.TclError:
                pass
        style = ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('.', font=self.fonts['body'], background=BG, foreground=TEXT, focuscolor=PANEL,
                        bordercolor=BORDER, lightcolor=BG, darkcolor=BG, troughcolor=PANEL,
                        selectbackground=AZUL, selectforeground='#ffffff', insertcolor=TEXT)

        # Rounded pieces, pre-rendered by tools/render_brand.py
        self.rounded_element(style, 'Card.bg', 'card', border=20)
        self.rounded_element(style, 'Badge.bg', 'badge', border=15)
        self.rounded_element(style, 'Rounded.Button.bg', 'btn', [
            ('disabled', 'btn_disabled'), ('pressed', 'btn_pressed'), ('active', 'btn_hover')])
        self.rounded_element(style, 'Primary.Button.bg', 'primary', [
            ('disabled', 'primary_disabled'), ('pressed', 'primary_pressed'), ('active', 'primary_hover')])
        self.rounded_element(style, 'Rounded.Entry.field', 'field', [
            ('disabled', 'field_disabled'), ('focus', 'field_focus')])
        self.rounded_element(style, 'Pill.Entry.field', 'pill', [
            ('disabled', 'pill_disabled'), ('focus', 'pill_focus')], border=22)
        self.rounded_element(style, 'Rounded.Combobox.field', 'field', [
            ('disabled', 'field_disabled'), ('focus', 'field_focus'), ('active', 'field_focus')])
        self.rounded_element(style, 'Rounded.Checkbutton.indicator', 'check_off', [
            ('disabled', 'selected', 'check_on_disabled'), ('disabled', 'check_off_disabled'),
            ('selected', 'check_on'), ('active', 'check_hover')], border=0)
        self.rounded_element(style, 'Rounded.Vertical.Scrollbar.thumb', 'thumb', [
            ('pressed', 'thumb_hover'), ('active', 'thumb_hover')], border=(0, 5, 0, 5))
        self.rounded_element(style, 'Rounded.Horizontal.Progressbar.trough', 'track', border=(5, 0, 5, 0))
        self.rounded_element(style, 'Rounded.Horizontal.Progressbar.pbar', 'bar', border=(5, 0, 5, 0))

        style.layout('Card.TFrame', [('Card.bg', {'sticky': 'nswe'})])
        style.configure('Card.TFrame', background=BG)
        style.configure('TFrame', background=BG)
        style.configure('Panel.TFrame', background=PANEL)
        style.configure('TLabel', background=BG, foreground=TEXT)
        style.configure('Muted.TLabel', foreground=MUTED)
        style.configure('Display.TLabel', background=BG, foreground=TEXT, font=self.fonts['display'])
        style.configure('Panel.TLabel', background=PANEL, foreground=TEXT, font=self.fonts['label'])
        style.configure('PanelMuted.TLabel', background=PANEL, foreground=MUTED, font=self.fonts['small'])
        style.configure('PanelStatus.TLabel', background=PANEL, foreground=TEXT, font=self.fonts['body'])
        style.configure('Percent.TLabel', background=PANEL, foreground=LILA, font=(self.fonts['label'][0], 12, 'bold'))
        style.configure('Section.TLabel', background=PANEL, foreground=LILA, font=self.fonts['section'])
        style.configure('Placeholder.TLabel', background=FIELD, foreground=DISABLED_FG, font=self.fonts['search'])
        style.layout('Badge.TLabel', [('Badge.bg', {'sticky': 'nswe', 'children': [
            ('Label.padding', {'sticky': 'nswe', 'children': [('Label.label', {'sticky': 'nswe'})]})]})])
        style.configure('Badge.TLabel', background=PANEL, foreground=LILA, font=self.fonts['section'],
                        padding=(14, 6), anchor='center')

        def button_layout(element):
            return [(element, {'sticky': 'nswe', 'children': [('Button.padding', {'sticky': 'nswe', 'children': [
                ('Button.label', {'sticky': 'nswe'})]})]})]
        style.layout('TButton', button_layout('Rounded.Button.bg'))
        style.layout('Small.TButton', button_layout('Rounded.Button.bg'))
        style.layout('Primary.TButton', button_layout('Primary.Button.bg'))
        style.configure('TButton', background=PANEL, foreground=TEXT, padding=(16, 10), font=self.fonts['label'],
                        anchor='center')
        corners = [('disabled', PANEL), ('pressed', PANEL), ('active', PANEL), ('', PANEL)]
        bg_corners = [(state, BG) for state, _ in corners]
        style.map('TButton', foreground=[('disabled', DISABLED_FG)], background=corners)
        style.configure('Small.TButton', background=BG, padding=(13, 7), font=self.fonts['small'])
        style.map('Small.TButton', background=bg_corners)
        style.configure('Primary.TButton', foreground='#ffffff')
        style.map('OnBg.Primary.TButton', foreground=[('disabled', DISABLED_FG)], background=bg_corners)
        style.map('Primary.TButton', foreground=[('disabled', DISABLED_FG)], background=corners)

        def entry_layout(element):
            return [(element, {'sticky': 'nswe', 'children': [('Entry.padding', {'sticky': 'nswe', 'children': [
                ('Entry.textarea', {'sticky': 'nswe'})]})]})]
        style.layout('TEntry', entry_layout('Rounded.Entry.field'))
        style.layout('Search.TEntry', entry_layout('Pill.Entry.field'))
        style.configure('TEntry', foreground=TEXT, fieldbackground=FIELD, padding=(12, 9), insertcolor=TEXT)
        style.map('TEntry', foreground=[('disabled', DISABLED_FG)])
        style.configure('Search.TEntry', padding=(20, 12))
        style.layout('TCombobox', [('Rounded.Combobox.field', {'sticky': 'nswe', 'children': [
            ('Combobox.padding', {'expand': '1', 'sticky': 'nswe', 'children': [
                ('Combobox.downarrow', {'side': 'right', 'sticky': 'ns'}),
                ('Combobox.textarea', {'sticky': 'nswe'})]})]})])
        style.configure('TCombobox', foreground=TEXT, fieldbackground=FIELD, background=FIELD, arrowcolor=LILA,
                        arrowsize=13, padding=(12, 8, 10, 8), bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD)
        style.map('TCombobox', foreground=[('disabled', DISABLED_FG), ('readonly', TEXT)],
                  fieldbackground=[('readonly', FIELD)], background=[('disabled', DISABLED_BG), ('', FIELD)],
                  bordercolor=[('disabled', DISABLED_BG), ('', FIELD)], arrowcolor=[('disabled', DISABLED_FG)],
                  lightcolor=[('disabled', DISABLED_BG), ('', FIELD)], darkcolor=[('disabled', DISABLED_BG), ('', FIELD)],
                  selectbackground=[('readonly', FIELD)], selectforeground=[('readonly', TEXT)])
        style.layout('TCheckbutton', [('Checkbutton.padding', {'sticky': 'nswe', 'children': [
            ('Rounded.Checkbutton.indicator', {'side': 'left', 'sticky': ''}),
            ('Checkbutton.label', {'side': 'left', 'sticky': 'nswe'})]})])
        style.configure('TCheckbutton', background=PANEL, foreground=TEXT, font=self.fonts['label'], padding=(0, 4))
        style.map('TCheckbutton', background=[('active', PANEL)], foreground=[('disabled', DISABLED_FG)])

        style.layout('Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])
        style.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=40,
                        font=self.fonts['body'], borderwidth=0, relief='flat')
        style.configure('Treeview.Heading', background=PANEL, foreground=MUTED, padding=(10, 10),
                        font=self.fonts['heading'], borderwidth=0, relief='flat',
                        bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
        style.map('Treeview.Heading', background=[('active', PANEL)], foreground=[('active', LILA)])
        style.map('Treeview', background=[('selected', '#3A2FA8')], foreground=[('selected', '#ffffff')])
        style.layout('Vertical.TScrollbar', [('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
            ('Rounded.Vertical.Scrollbar.thumb', {'expand': '1', 'sticky': 'nswe'})]})])
        style.configure('Vertical.TScrollbar', troughcolor=PANEL, background=PANEL, borderwidth=0,
                        bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
        style.layout('Horizontal.TProgressbar', [('Rounded.Horizontal.Progressbar.trough', {'sticky': 'nswe', 'children': [
            ('Rounded.Horizontal.Progressbar.pbar', {'side': 'left', 'sticky': 'ns'})]})])
        style.configure('Horizontal.TProgressbar', background=PANEL, troughcolor=PANEL, thickness=8, borderwidth=0)
        self.root.option_add('*TCombobox*Listbox.background', PANEL)
        self.root.option_add('*TCombobox*Listbox.foreground', TEXT)
        self.root.option_add('*TCombobox*Listbox.selectBackground', AZUL)
        self.root.option_add('*TCombobox*Listbox.selectForeground', '#ffffff')
        self.root.option_add('*TCombobox*Listbox.font', self.fonts['body'])
        self.root.option_add('*TCombobox*Listbox.relief', 'flat')

    def build(self):
        self.root.title(f'Beatly {VERSION}')
        self.root.geometry('1240x820')
        self.root.minsize(1060, 720)
        self.root.configure(bg=BG)
        self.style()
        body = ttk.Frame(self.root, padding=20)
        body.pack(fill='both', expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # ── Sidebar: brand, sources and settings ─────────────────────────────
        sidebar = self.card(body, padding=(22, 22, 22, 18))
        sidebar.grid(row=0, column=0, sticky='nsw', padx=(0, 18))
        side = ttk.Frame(sidebar, style='Panel.TFrame', width=268)
        side.pack(fill='both', expand=True)
        self.brand_image = tk.PhotoImage(file=str(asset_root() / 'beatly' / 'beatly_header.png'))
        ttk.Label(side, image=self.brand_image, background=PANEL).pack(anchor='w')

        self.section(side, 'AGREGAR MÚSICA', top=20)
        self.button(side, 'Cargar listas…', self.pick_files, True).pack(fill='x', pady=(0, 8))
        self.button(side, 'Pegar enlaces…', self.paste_dialog).pack(fill='x', pady=(0, 8))
        self.button(side, 'Sesión de YouTube…', self.session_dialog).pack(fill='x')
        ttk.Label(side, text='TXT · CSV · JSON · Excel · Word · M3U', style='PanelMuted.TLabel').pack(anchor='w', pady=(8, 0))

        self.section(side, 'GUARDAR EN')
        self.folder_entry = ttk.Entry(side, textvariable=self.folder, font=self.fonts['body'])
        self.folder_entry.pack(fill='x', pady=(0, 8))
        folder_actions = ttk.Frame(side, style='Panel.TFrame')
        folder_actions.pack(fill='x')
        folder_actions.columnconfigure((0, 1), weight=1, uniform='folder')
        self.button(folder_actions, 'Elegir…', self.pick_folder).grid(row=0, column=0, sticky='ew', padx=(0, 4))
        ttk.Button(folder_actions, text='Abrir', command=self.open_folder, cursor='hand2').grid(
            row=0, column=1, sticky='ew', padx=(4, 0))
        ttk.Label(side, text='Nombre de la carpeta', style='PanelMuted.TLabel').pack(anchor='w', pady=(12, 6))
        self.folder_name_entry = ttk.Entry(side, textvariable=self.folder_name, font=self.fonts['body'])
        self.folder_name_entry.pack(fill='x')
        ttk.Label(side, textvariable=self.target_hint, style='PanelMuted.TLabel', wraplength=260,
                  justify='left').pack(anchor='w', pady=(6, 0))
        self.update_target()

        self.section(side, 'AUDIO')
        audio = ttk.Frame(side, style='Panel.TFrame')
        audio.pack(fill='x')
        ttk.Label(audio, text='Formato', style='Panel.TLabel').pack(side='left')
        self.format_box = ttk.Combobox(audio, values=list(FORMATS), textvariable=self.format, state='readonly',
                                       width=8, font=self.fonts['body'])
        self.format_box.pack(side='right')
        self.normalize_box = ttk.Checkbutton(side, text='Normalizar volumen', variable=self.normalize, cursor='hand2')
        self.normalize_box.pack(anchor='w', pady=(10, 0))
        ttk.Label(side, text=f'Se descartan las canciones de {clock(MAX_SONG)} o más.', style='PanelMuted.TLabel',
                  wraplength=260, justify='left').pack(anchor='w', pady=(8, 0))

        # ── Main column ──────────────────────────────────────────────────────
        main = ttk.Frame(body)
        main.grid(row=0, column=1, sticky='nsew')

        search = ttk.Frame(main)
        search.pack(fill='x', pady=(0, 22))
        self.search_entry = ttk.Entry(search, textvariable=self.query, style='Search.TEntry', font=self.fonts['search'])
        self.search_entry.pack(side='left', fill='x', expand=True, padx=(0, 10))
        self.search_entry.bind('<Return>', lambda event: self.search())
        placeholder = ttk.Label(search, text='Busca canciones o artistas en YouTube…', style='Placeholder.TLabel',
                                cursor='xterm')
        def update_placeholder(*_):
            if self.query.get() or self.root.focus_get() is self.search_entry:
                placeholder.place_forget()
            else:
                placeholder.place(in_=self.search_entry, x=21, rely=0.5, anchor='w')
        placeholder.bind('<Button-1>', lambda event: self.search_entry.focus_set())
        self.search_entry.bind('<FocusIn>', update_placeholder, add='+')
        self.search_entry.bind('<FocusOut>', update_placeholder, add='+')
        self.query.trace_add('write', update_placeholder)
        self.root.after(50, update_placeholder)
        search_button = self.button(search, 'Buscar', self.search, True)
        search_button.configure(style='OnBg.Primary.TButton')
        search_button.pack(side='left', ipady=3, ipadx=12)

        heading = ttk.Frame(main)
        heading.pack(fill='x')
        ttk.Label(heading, text='Tu lista', style='Display.TLabel').pack(side='left')
        ttk.Label(heading, textvariable=self.count, style='Muted.TLabel').pack(side='right', anchor='s', pady=(0, 6))
        chips = ttk.Frame(main)
        chips.pack(fill='x', pady=(8, 12))
        self.small_button(chips, 'Seleccionar todas', lambda: self.select(True)).pack(side='left', padx=(0, 6))
        self.small_button(chips, 'Quitar selección', lambda: self.select(False)).pack(side='left', padx=(0, 6))
        self.small_button(chips, 'Reintentar fallidas', self.retry).pack(side='left', padx=(0, 6))
        self.small_button(chips, 'Vaciar lista', self.clear).pack(side='left')
        self.small_button(chips, 'Guardar informe…', self.report).pack(side='right')

        # Bottom bar (packed before the table so it always keeps its space)
        bar = self.card(main, padding=(20, 16, 16, 16))
        bar.pack(side='bottom', fill='x', pady=(14, 0))
        bar_inner = ttk.Frame(bar, style='Panel.TFrame')
        bar_inner.pack(fill='x')
        self.button(bar_inner, 'Descargar seleccionadas', self.download, True).pack(side='right', ipady=4)
        self.stop_button = ttk.Button(bar_inner, text='Detener', command=self.stop, state='disabled', cursor='hand2')
        self.stop_button.pack(side='right', padx=(0, 8), ipady=4)

        status = ttk.Frame(bar_inner, style='Panel.TFrame')
        status.pack(side='left', fill='x', expand=True, padx=(0, 18))
        status_label = ttk.Label(status, textvariable=self.status, style='PanelStatus.TLabel', justify='left')
        status_label.pack(anchor='w', fill='x')
        status.bind('<Configure>', lambda event: status_label.configure(wraplength=max(160, event.width - 4)))
        meter = ttk.Frame(status, style='Panel.TFrame')
        meter.pack(fill='x', pady=(10, 0))
        ttk.Label(meter, textvariable=self.percent, style='Percent.TLabel', width=6, anchor='e').pack(side='right')
        self.progress = ttk.Progressbar(meter, maximum=100)
        self.progress.pack(side='left', fill='x', expand=True, padx=(0, 10))

        table_card = self.card(main, padding=(10, 8, 6, 10))
        table_card.pack(fill='both', expand=True)
        table = ttk.Frame(table_card, style='Panel.TFrame')
        table.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(table, columns=('pick', 'title', 'duration', 'state', 'error'), show='headings', selectmode='browse')
        for name, text, width, stretch in [
            ('pick', '✓', 44, False), ('title', 'Canción / enlace', 360, True),
            ('duration', 'Duración', 100, False), ('state', 'Estado', 210, False), ('error', 'Detalle', 200, True)]:
            anchor = 'w' if name in {'title', 'state', 'error'} else 'center'
            self.tree.heading(name, text=text.upper(), anchor=anchor)
            self.tree.column(name, width=width, minwidth=35, stretch=stretch, anchor=anchor)
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y', padx=(6, 0), pady=(40, 4))
        # Tk gives priority to the tags created first: the current song must win over the stripes.
        self.tree.tag_configure('current', background='#2E2690')
        self.tree.tag_configure('even', background=PANEL)
        self.tree.tag_configure('odd', background='#1A1650')
        self.tree.tag_configure('downloaded', foreground=SUCCESS)
        self.tree.tag_configure('exists', foreground=MUTED)
        self.tree.tag_configure('failed', foreground=DANGER)
        self.tree.tag_configure('discarded', foreground=WARNING)
        for active in ('reviewing', 'downloading', 'converting'):
            self.tree.tag_configure(active, foreground=LILA)
        self.tree.bind('<ButtonRelease-1>', self.toggle)
        self.tree.bind('<space>', self.toggle)
        self.tree.bind('<<TreeviewSelect>>', self.selected_detail)

    def update_target(self, *_):
        target = destination(self.folder.get() or '.', self.folder_name.get())
        self.target_hint.set('Se guardará en: …' + os.sep + os.sep.join(target.parts[-2:]))

    def refresh(self):
        entries = self.library.snapshot()
        selected = sum(bool(entry['selected']) for entry in entries)
        completed = sum(entry['state'] in {'downloaded', 'exists'} for entry in entries)
        self.count.set(f'{len(entries)} pistas · {selected} seleccionadas · {completed} terminadas')
        signature = repr((entries, self.current))
        if signature == self.signature:
            return
        self.signature = signature
        existing = set(self.tree.get_children())
        for index, entry in enumerate(entries):
            tags = (entry['state'], 'odd' if index % 2 else 'even') + (('current',) if entry['id'] == self.current else ())
            duration = entry.get('duration')
            duration_text = f'{int(duration)//60}:{int(duration)%60:02}' if duration else '—'
            values = ('✓' if entry['selected'] else '○', entry['title'], duration_text,
                      STATES.get(entry['state'], entry['state']), entry.get('error', ''))
            if entry['id'] in existing:
                self.tree.item(entry['id'], values=values, tags=tags)
                existing.remove(entry['id'])
            else:
                self.tree.insert('', 'end', iid=entry['id'], values=values, tags=tags)
        for id in existing:
            self.tree.delete(id)

    def toggle(self, event):
        if self.busy:
            return
        id = self.tree.focus() if event.keysym == 'space' else self.tree.identify_row(event.y)
        if event.keysym != 'space' and self.tree.identify_column(event.x) != '#1':
            return
        entry = next((entry for entry in self.library.snapshot() if entry['id'] == id), None)
        if entry:
            self.library.update(id, selected=not entry['selected'])
            self.refresh()
        return 'break'

    def selected_detail(self, event):
        if self.busy:
            return
        id = self.tree.focus()
        entry = next((entry for entry in self.library.snapshot() if entry['id'] == id), None)
        if entry:
            self.status.set(entry.get('error') or entry.get('path') or entry['url'])

    def select(self, value):
        with self.library.lock:
            for entry in self.library.entries:
                entry['selected'] = value
            self.library.save()
        self.refresh()

    def pick_files(self):
        files = filedialog.askopenfilenames(title='Cargar listas de canciones',
            filetypes=[('Listas compatibles', '*.txt *.csv *.tsv *.json *.xlsx *.docx *.m3u *.m3u8'), ('Todos los archivos', '*.*')])
        if files:
            self.load_files(files)

    def load_files(self, files):
        added, errors = 0, []
        loaded = []
        for file in files:
            try:
                added += self.library.add(read_list(file))
                loaded.append(Path(file).stem)
            except Exception as exc:
                errors.append(f'{Path(file).name}: {exc}')
        if loaded:
            # By default the music goes into a folder named after the list file.
            self.folder_name.set(folder_name(loaded[0]))
        self.refresh()
        self.status.set(f'{added} enlaces agregados. Selecciona las pistas y la carpeta de destino.')
        if errors:
            messagebox.showwarning('Algunas listas no se pudieron abrir', '\n'.join(errors)[:1500])

    def paste_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title('Pegar enlaces o una playlist')
        dialog.geometry('650x380')
        dialog.configure(bg=BG)
        ttk.Label(dialog, text='Pega los enlaces, uno por línea. También sirve texto con enlaces.',
                  padding=(18, 16, 18, 10)).pack(anchor='w')
        text = tk.Text(dialog, bg=FIELD, fg=TEXT, insertbackground=TEXT, font=(self.fonts['body'][0], 11), wrap='word',
                       relief='flat', padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER,
                       highlightcolor=VIOLETA, selectbackground=AZUL, selectforeground='#ffffff')
        text.pack(fill='both', expand=True, padx=18)
        def add():
            candidates = text_entries(text.get('1.0', 'end'))
            if not candidates:
                messagebox.showwarning('Sin enlaces', 'No encontré enlaces de YouTube, SoundCloud o Vimeo.', parent=dialog)
                return
            added = self.library.add(candidates)
            self.status.set(f'{added} enlaces agregados.')
            dialog.destroy()
            self.refresh()
        ttk.Button(dialog, text='Agregar a la lista', command=add, style='Primary.TButton', cursor='hand2').pack(pady=16)
        text.focus_set()

    def search(self):
        query = self.query.get().strip()
        if not 2 <= len(query) <= 200:
            messagebox.showwarning('Buscar canciones', 'Escribe entre 2 y 200 caracteres.')
            return
        def action():
            candidates = self.downloader.discover('ytsearch20:' + query)
            added = self.library.add(candidates)
            self.events.put(('message', f'{added} resultados agregados. Revisa y selecciona los que quieras.'))
        self.work(action, 'Buscando canciones…')

    def session_dialog(self):
        from descargador.source_auth import save_cookies, MAX_COOKIE_BYTES
        file = filedialog.askopenfilename(title='Elegir sesión de YouTube (cookies.txt)', filetypes=[('Sesión de texto', '*.txt')])
        if not file:
            return
        try:
            with Path(file).open('rb') as source:
                save_cookies(self.library.root, source.read(MAX_COOKIE_BYTES + 1))
            self.status.set('Sesión de YouTube guardada solo en esta PC.')
        except Exception as exc:
            messagebox.showerror('No se pudo cargar la sesión', str(exc))

    def pick_folder(self):
        folder = filedialog.askdirectory(title='Carpeta donde guardar la música')
        if folder:
            self.folder.set(folder)

    def work(self, action, message):
        if self.busy:
            return
        self.busy = True
        self.downloader.stop.clear()
        self.status.set(message)
        self.progress['value'] = 0
        for button in self.buttons:
            button.configure(state='disabled')
        self.stop_button.configure(state='normal')
        self.format_box.configure(state='disabled')
        self.normalize_box.configure(state='disabled')
        self.folder_entry.configure(state='disabled')
        self.folder_name_entry.configure(state='disabled')
        self.search_entry.configure(state='disabled')
        self.current = None
        self.percent.set('0 %')
        def execute():
            try:
                action()
            except Exception as exc:
                self.events.put(('error', safe_error(exc)))
            finally:
                self.events.put(('finished',))
        self.thread = threading.Thread(target=execute, daemon=False, name='beat-desktop-download')
        self.thread.start()

    def download(self):
        if not self.folder.get().strip():
            messagebox.showwarning('Carpeta', 'Elige dónde guardar la música.')
            return
        if not any(entry['selected'] for entry in self.library.snapshot()):
            messagebox.showwarning('Seleccionar canciones', 'Marca al menos una pista.')
            return
        base, name = self.folder.get(), folder_name(self.folder_name.get())
        folder, format, normalize = str(destination(base, name)), self.format.get(), self.normalize.get()
        with self.library.lock:
            self.library.data['preferences'].update(folder=base, folder_name=name, format=format, normalize=normalize)
            for entry in self.library.entries:
                if entry['selected']:
                    entry.update(state='pending', error='')
            self.library.save()
        self.work(lambda: self.downloader.run(folder, format, normalize), 'Preparando las descargas…')

    def retry(self):
        with self.library.lock:
            for entry in self.library.entries:
                entry['selected'] = entry['state'] in {'failed', 'stopped', 'pending'}
            self.library.save()
        self.refresh()
        self.download()

    def stop(self):
        self.downloader.stop.set()
        self.status.set('Deteniendo la tarea actual…')
        self.stop_button.configure(state='disabled')

    def clear(self):
        if self.library.entries and messagebox.askyesno('Vaciar lista', '¿Quieres quitar los enlaces de esta lista? Los archivos descargados se conservan.'):
            with self.library.lock:
                self.library.data['entries'] = []
                self.library.save()
            self.refresh()

    def report(self):
        path = filedialog.asksaveasfilename(title='Guardar informe de la lista', defaultextension='.csv',
                                          filetypes=[('Informe CSV', '*.csv')])
        if not path:
            return
        def cell(value):
            value = str(value or '')
            return "'" + value if value.startswith(('=', '+', '-', '@')) else value
        try:
            with open(path, 'w', newline='', encoding='utf-8-sig') as output:
                writer = csv.writer(output)
                writer.writerow(['Título', 'URL', 'Estado', 'Archivo', 'Error'])
                for entry in self.library.snapshot():
                    writer.writerow([cell(entry.get(key)) for key in ('title', 'url', 'state', 'path', 'error')])
            self.status.set('Informe guardado.')
        except OSError as exc:
            messagebox.showerror('No se pudo guardar el informe', str(exc))

    def open_folder(self):
        try:
            path = destination(self.folder.get(), self.folder_name.get()).resolve()
            path.mkdir(parents=True, exist_ok=True)
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror('No se pudo abrir la carpeta', str(exc))

    def poll(self):
        message = None
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == 'progress':
                    self.progress['value'] = event[1]
                    self.percent.set(f'{int(event[1])} %')
                elif event[0] == 'track':
                    self.current = event[1]
                    self.status.set(f'Descargando canción {event[2]} de {event[3]}…')
                    self.refresh()
                    if self.tree.exists(event[1]):
                        self.tree.see(event[1])
                elif event[0] in {'error', 'message'}:
                    message = event[1]
                elif event[0] == 'finished':
                    self.busy = False
                    for button in self.buttons:
                        button.configure(state='normal')
                    self.stop_button.configure(state='disabled')
                    self.format_box.configure(state='readonly')
                    self.normalize_box.configure(state='normal')
                    self.folder_entry.configure(state='normal')
                    self.folder_name_entry.configure(state='normal')
                    self.search_entry.configure(state='normal')
                    self.current = None
                    entries = self.library.snapshot()
                    errors = sum(entry['state'] == 'failed' for entry in entries)
                    done = sum(entry['state'] in {'downloaded', 'exists'} for entry in entries)
                    discarded = self.downloader.discarded
                    summary = f'Tarea terminada. {done} pistas listas · {errors} con errores'
                    summary += f' · {len(discarded)} descartadas por durar 4 min o más.' if discarded else '.'
                    self.status.set(message or summary)
                    if self.closing:
                        self.root.destroy()
                        return
                    if discarded:
                        self.refresh()
                        names = '\n'.join(f'• {entry["title"]} ({clock(entry["duration"])})' for entry in discarded[:25])
                        if len(discarded) > 25:
                            names += f'\n… y {len(discarded) - 25} más.'
                        messagebox.showwarning(
                            'Canciones descartadas',
                            f'{len(discarded)} canción(es) duran {clock(MAX_SONG)} o más y no se descargaron:\n\n{names}\n\n'
                            'Siguen en la tabla marcadas como «Descartada».')
        except queue.Empty:
            pass
        if message:
            self.status.set(message)
        self.refresh()
        self.root.after(180, self.poll)

    def close(self):
        if self.busy:
            if not messagebox.askyesno('Cerrar Beatly', 'Hay una tarea en curso. ¿Quieres detenerla y cerrar?'):
                return
            self.closing = True
            self.stop()
        else:
            self.library.save()
            self.root.destroy()
