"""Bhash Yantra's Hindi-first desktop interface."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import queue
import sys
from textwrap import fill
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from .android import AndroidTarget, Toolchain
from .android_debug import debug_android
from .bhash_syntax import CONSTRUCTS, KEYWORDS, check_syntax
from .clipboard import COMMANDS, ReadOnlyText, clipboard_action, enable_clipboard
from .config import loads
from .debug import DebugEvent, WebDebugger, adapter_path, scalar_value
from .debug_view import DebugView
from .editor import BhashEditor
from .errors import StudioError
from .keyboard import enable_hindi_input
from .path_picker import choose_path, jar_file, java_program
from .project import BUILD_DIRECTORY, CONFIG, FILES, SOURCE, WEB_FILES, WEB_PROFILES, LocalPath, Project, digest, project_files
from .project_tree import ProjectTree
from .python_project import run_python_project
from .settings import (load_breakpoints, load_project_session, load_session, load_settings,
                       save_breakpoints, save_project_session, save_session, save_settings, settings_path)
from .targets import validate_snapshot
from .signature_help import LanguageServer
from .lookup import ReferenceWindow
from .line_numbers import LineNumbers
from .language_actions import ACTIONS, language_action
from .compiler_options import project_profile, with_profile
from .web import DEFAULT_PROFILES, WebTarget, validate_profiles, validate_web


APP_NAME = "भाष यंत्र"


def move_to_trash(path):
    try:
        if sys.platform == "win32":
            from send2trash.win.modern import send2trash
        else:
            from send2trash import send2trash
    except ImportError as error:
        raise StudioError("कूड़ेदान के लिए भाष यंत्र की निर्भरताएँ स्थापित करें — python -m pip install .") from error
    send2trash(str(path))
    if path.exists():
        raise OSError("फ़ाइल अपने मूल स्थान पर है।")


HELP = '''भाष यंत्र में आपका स्वागत है

नई परियोजना के लिए ऐप का नाम और नए फ़ोल्डर का नाम लिखें। उसका मूल फ़ोल्डर चुनें। पहले से बनी परियोजना खोलने के लिए उसकी परियोजना.भाषविन्यास फ़ाइल चुनें।

परियोजना.भाषविन्यास में नाम, लक्ष्य और अनुमतियाँ हैं। सत्य, असत्य और रिक्त भाष के मूल मान हैं। ऐप की पहचान बनाए रखें, ताकि उसके अद्यतन उसी ऐप पर लगें।

पर्दा.भाषदृश्य में स्तंभ, पंक्ति, पाठ, प्रविष्टि और बटन लिखें। प्रविष्टि और परिणाम दिखाने वाले पाठ को अलग पहचान दें। बटन के इनपुटसे में प्रविष्टि की पहचान और परिणाममें में पाठ की पहचान लिखें। दबानेपर वाला फलन मुख्य.bhash में एक पाठ लेता है और एक पाठ लौटाता है।

सहेजें से खुली फ़ाइल सहेजें। टैब या भाष यंत्र बंद करने पर अधूरी लिखावट परियोजना के .studio फ़ोल्डर में रखी जाती है। अगली बार परियोजना खोलने पर खुले टैब और उनकी लिखावट लौट आती है। बंद किए गए टैब की लिखावट पाने के लिए फ़ाइल फिर खोलें। जाँच और निर्माण से पहले खुली फ़ाइलें सहेजी जाती हैं।

बाईं ओर परियोजना की फ़ाइलें दिखती हैं। फ़ोल्डर खोलें और पाठ फ़ाइल पर दो बार क्लिक करें। किसी फ़ोल्डर पर दायाँ क्लिक करके उसमें फ़ाइल या फ़ोल्डर बनाएँ या फ़ाइल आयात करें। हर टैब पर उसे बंद करने का चिह्न है। भाष फ़ाइल में शब्द डालें और रचना डालें से लिखावट जोड़ें। भाष के आरक्षित शब्द बैंगनी रंग में दिखाई देते हैं। लिखते समय नीचे और ऊपर के तीर से सुझाव चुनें। टैब या एंटर से उसे डालें और एस्केप से सूची बंद करें।

पूर्वावलोकन केवल दृश्य की बनावट दिखाता है। बटन का भाष फलन उपकरण पर चलता है। पूरी भाष जाँच निर्माण के समय कंपाइलर करता है।

संपादन मेनू या दाएँ क्लिक से पाठ की प्रतिलिपि बनाएँ और संपादन योग्य स्थान पर चिपकाएँ। त्रुटि, फलन सहायता और कार्य विवरण से भी पाठ चुनकर प्रतिलिपि बना सकते हैं। पुराने पैकेज और निर्माण विवरण हटाने के लिए bhash-studio-builds पर दायाँ क्लिक करके पूर्व निर्माण हटाओ चुनें।

औज़ार में आधिकारिक भाष कंपाइलर 0.33.0 की जार फ़ाइल, जावा कार्यक्रम और एंड्रॉयड औज़ार फ़ोल्डर चुनें। एंड्रॉयड स्तर 36, निर्माण औज़ार 35.0.0 और मूल विकास औज़ार 28.2.13676358 स्थापित होने चाहिए।

फ़ाइल मेनू से नई फ़ाइल बनाएँ या बाहर की फ़ाइल की प्रति परियोजना में आयात करें। एंड्रॉयड निर्यात से उत्पन्न परियोजना बनाएँ। ऐप बनाएँ से परीक्षण पैकेज बनाएँ। उपकरण पर चलाएँ से पैकेज बनाकर चालू एमुलेटर या अधिकृत फ़ोन पर स्थापित करें। एक से अधिक उपकरण होने पर औज़ार में उपकरण की पहचान लिखें। निर्माण के परिणाम परियोजना के bhash-studio-builds फ़ोल्डर में मिलेंगे।

औज़ार मेनू से bhash.project वाली पाइथन परियोजना का परिवेश तैयार करें, उसकी जाँच करें या कार्यक्रम चलाएँ। वेब और एंड्रॉयड के लिए उनके अपने निर्माण और डिबगिंग मेनू हैं।
'''


class Form(tk.Toplevel):
    def __init__(self, parent, title, fields, action="स्वीकार करें", paths=None, choices=None):
        super().__init__(parent)
        enable_hindi_input(self)
        self.title(title)
        self.result = None
        self.transient(parent)
        self.resizable(True, False)
        self.columnconfigure(1, weight=1)
        self.entries = {}
        self.paths = paths or {}
        for index, (key, label, value) in enumerate(fields):
            ttk.Label(self, text=label).grid(row=index, column=0, padx=12, pady=8, sticky="w")
            if choices and key in choices:
                entry = ttk.Combobox(self, width=62, values=choices[key], state="readonly")
                entry.set(value)
            else:
                entry = ttk.Entry(self, width=65)
                entry.insert(0, value)
            enable_clipboard(entry)
            entry.grid(row=index, column=1, padx=12, pady=8, sticky="ew")
            self.entries[key] = entry
            if key in self.paths:
                entry.configure(state="readonly")
                ttk.Button(self, text="चुनें…", command=lambda key=key, label=label: self.browse(key, label)).grid(
                    row=index, column=2, padx=(0, 12), pady=8,
                )
        actions = ttk.Frame(self)
        actions.grid(row=len(fields), column=0, columnspan=3, pady=12)
        ttk.Button(actions, text=action, command=self.accept).pack(side="left", padx=8)
        ttk.Button(actions, text="रद्द करें", command=self.destroy).pack(side="left", padx=8)
        self.bind("<Escape>", lambda _: self.destroy())
        self.grab_set()
        next(iter(self.entries.values())).focus_set()

    def accept(self):
        self.result = {key: entry.get() if key in self.paths else entry.get().strip()
                       for key, entry in self.entries.items()}
        self.destroy()

    def browse(self, key, title):
        path = choose_path(self, title, self.paths[key])
        if path is not None:
            entry = self.entries[key]
            entry.configure(state="normal")
            entry.delete(0, "end")
            entry.insert(0, path)
            entry.configure(state="readonly")


class Studio:
    def __init__(self, root, project=None, tools=None, settings_file=None, compiler_override=None, *, installed=False):
        self.root = root
        self.syntax_pool = ThreadPoolExecutor(max_workers=1)
        self.signature_pool = ThreadPoolExecutor(max_workers=1)
        self.language_server = LanguageServer()
        enable_hindi_input(root)
        self.project = None
        self.buffers = {}
        self.web_port = None
        self.debug_commands = None
        self.debug_sources = set()
        self.debug_location = None
        self.breakpoints = {}
        self.hashes = {}
        self.active = None
        self.editors = {}
        self.file_states = {}
        self.pressed_close = None
        self.tools = tools or Toolchain.discover()
        self.installed = installed
        self.bundled_compiler = self.tools.compiler if installed else ""
        self.device = ""
        self.settings_file = settings_file if settings_file is not None else settings_path()
        self.session_file = self.settings_file.with_name("session.json")
        settings_error = None
        try:
            self.tools, self.device = load_settings(self.settings_file, self.tools, installed=installed)
        except StudioError as error:
            settings_error = str(error)
        self.compiler_override = compiler_override
        self.messages = queue.Queue()
        self.cancel = threading.Event()
        self.worker = None
        self.python_running = False
        self.closing = False
        root.title(APP_NAME)
        root.geometry("1280x820")
        root.minsize(920, 620)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TLabel", font=("Nirmala UI", 11))
        style.configure("TButton", font=("Nirmala UI", 11), padding=6)
        self.create_menu_bar()
        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=14)
        self.explorer = ProjectTree(panes, self.select_file, self.guard,
                                    self.new_file, self.new_folder, self.import_file, self.trash_files,
                                    self.cleanup_builds)
        self.explorer.configure(width=240)
        panes.add(self.explorer, weight=0)
        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, weight=3)
        panes.add(right, weight=2)
        helpers = ttk.Frame(left)
        helpers.pack(fill="x", pady=(6, 0))
        self.configure_tab_style(style)
        self.notebook = ttk.Notebook(left, style="Yantra.TNotebook")
        self.notebook.pack(fill="both", expand=True, pady=6)
        self.notebook.enable_traversal()
        self.notebook.bind("<<NotebookTabChanged>>", self.tab_changed)
        self.notebook.bind("<ButtonPress-1>", self.press_tab_close)
        self.notebook.bind("<ButtonRelease-1>", self.release_tab_close)
        self.helpers = [
            self.insertion_menu(helpers, "शब्द डालें", ((word, (word, "")) for word in KEYWORDS)),
            self.insertion_menu(helpers, "रचना डालें", CONSTRUCTS.items()),
        ]
        self.preview = tk.Frame(right, background="#ffffff", padx=20, pady=20)
        self.preview.pack(fill="both", expand=True, padx=(12, 0), pady=6)
        self.debug_view = DebugView(right, self.show_debug_line, self.send_debug, self.edit_debug_variable)
        ttk.Label(root, text="कार्य विवरण").pack(anchor="w", padx=18)
        self.output = ReadOnlyText(root, height=5, wrap="word", font=("Nirmala UI", 11), padx=10)
        self.output.pack(fill="x", padx=14, pady=(4, 10))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.log("नई परियोजना बनाएँ या पहले से बनी परियोजना खोलें।")
        if settings_error:
            self.log(settings_error)
        if project:
            self.load(project)
        self.poll_timer = root.after(100, self.poll)
        root.bind("<Destroy>", self.stop_polling)

    @property
    def editor(self):
        return self.editors.get(self.active)

    def configure_tab_style(self, style):
        icon = self.tab_close_image = tk.PhotoImage(master=self.root, width=14, height=14)
        for offset in range(4, 10):
            icon.put("#334155", (offset, offset))
            icon.put("#334155", (13 - offset, offset))
        if "Yantra.close" not in style.element_names():
            style.element_create("Yantra.close", "image", icon, sticky="")
        style.layout("Yantra.TNotebook.Tab", [
            ("Notebook.tab", {"sticky": "nswe", "children": [
                ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
                    ("Notebook.label", {"side": "left", "sticky": ""}),
                    ("Yantra.close", {"side": "left", "sticky": ""}),
                ]}),
            ]}),
        ])

    def close_at(self, event):
        if self.notebook.identify(event.x, event.y) == "Yantra.close":
            index = self.notebook.index(f"@{event.x},{event.y}")
            return list(self.editors)[index]
        return None

    def press_tab_close(self, event):
        self.pressed_close = self.close_at(event)
        if self.pressed_close is not None:
            return "break"

    def release_tab_close(self, event):
        filename, self.pressed_close = self.pressed_close, None
        if filename is not None:
            if filename == self.close_at(event):
                self.guard(lambda: self.close_tab(filename))
            return "break"

    def open_tab(self, filename):
        frame = ttk.Frame(self.notebook)
        source_mode = Path(filename).suffix == ".bhash"
        editor = BhashEditor(frame, syntax_check=lambda source: self.submit_syntax(source, filename),
                             compiler_path=lambda: self.compiler_override or self.tools.compiler,
                             signature_check=lambda caret, site: self.submit_signature(filename, caret, site),
                             undo=True, wrap="none", font=("Nirmala UI", 13),
                             padx=12, pady=12, background="#f7f9fc", foreground="#182d43", insertwidth=2)
        vertical = ttk.Scrollbar(frame, orient="vertical", command=editor.yview)
        for _, _, method, shortcut in ACTIONS:
            editor.bind(shortcut, lambda _event, method=method: self.invoke_language(method))
        editor.bind("<Control-Shift-L>", lambda _event: self.open_reference())
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=editor.xview)
        numbers = LineNumbers(frame, editor)

        def sync_vertical(first, last):
            vertical.set(first, last)
            numbers.schedule()

        editor.configure(yscrollcommand=sync_vertical, xscrollcommand=horizontal.set)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        numbers.grid(row=0, column=0, sticky="ns")
        editor.grid(row=0, column=1, sticky="nsew")
        enable_clipboard(editor, (lambda event: self.breakpoint_command(filename, editor, event))
                         if source_mode else None)
        vertical.grid(row=0, column=2, sticky="ns")
        horizontal.grid(row=1, column=1, sticky="ew")
        if source_mode:
            status = ReadOnlyText(frame, height=3, width=1, wrap="word", relief="flat",
                                  background=ttk.Style(frame).lookup("TFrame", "background"),
                                  font=("Nirmala UI", 11))
            status_scroll = ttk.Scrollbar(frame, orient="vertical", command=status.yview)
            status.configure(yscrollcommand=status_scroll.set)
            status.grid(row=2, column=0, columnspan=2, sticky="ew")
            status_scroll.grid(row=2, column=2, sticky="ns")
            status.grid_remove()
            status_scroll.grid_remove()

            def update_status(*_):
                value = editor.syntax_status.get()
                status.set_text(value)
                numbers.schedule()
                if value:
                    status.yview_moveto(0)
                    status.configure(height=min(4, max(value.count("\n") + 1, 3 if len(value) > 120 else 1)))
                    status.grid()
                    status_scroll.grid()
                else:
                    status.grid_remove()
                    status_scroll.grid_remove()

            trace = editor.syntax_status.trace_add("write", update_status)
            status.bind("<Destroy>", lambda _: editor.syntax_status.trace_remove("write", trace))
            self.add_signature_panel(frame, editor)
        state = self.file_states.get(filename, {})
        editor.open_buffer(state.get("text", self.buffers[filename]), source_mode)
        if source_mode:
            editor.tag_configure("breakpoint", background="#ffe3e3")
            editor.tag_configure("debug_line", background="#ffeb9a")
            self.mark_debug_lines(filename, editor)
            if filename in self.debug_sources:
                editor.configure(state="disabled")
        cursor = state.get("cursor")
        if isinstance(cursor, str):
            editor.mark_set("insert", cursor)
        if "x" in state or "y" in state:
            editor.bind("<Map>", lambda _event: self.restore_view(editor, state))
        self.editors[filename] = editor
        self.notebook.add(frame, text=filename)
        return editor

    def submit_syntax(self, source, filename=None):
        tools = replace(self.tools, compiler=self.compiler_override) if self.compiler_override else self.tools
        if self.project and filename:
            buffers = {name: self.file_text(name) for name in self.editors if name.endswith(".bhash")}
            buffers[filename] = source
            return self.signature_pool.submit(self.language_server.diagnose, tools, self.project, filename, buffers)
        return self.syntax_pool.submit(check_syntax, tools, source)

    def submit_signature(self, filename, caret, site):
        tools = replace(self.tools, compiler=self.compiler_override) if self.compiler_override else self.tools
        buffers = {name: self.file_text(name) for name in self.editors if name.endswith(".bhash")}
        return self.signature_pool.submit(self.language_server.help, tools, self.project, filename, buffers, caret, site)

    def add_signature_panel(self, frame, editor):
        panel = ttk.Frame(frame, padding=(6, 4))
        panel.grid(row=3, column=0, columnspan=2, sticky="ew")
        panel.columnconfigure(0, weight=1)
        text = ReadOnlyText(panel, width=1, height=3, wrap="word", relief="flat",
                            background=ttk.Style(frame).lookup("TFrame", "background"),
                            font=("Nirmala UI", 11))
        text.grid(row=0, column=0, sticky="ew")
        link = ttk.Button(panel, text="GitHub संदर्भ")
        link.grid(row=1, column=0, sticky="w")
        panel.grid_remove()

        def display(help):
            if not help:
                panel.grid_remove()
                return
            lines = list(help.signatures[:4])
            if len(help.signatures) > 4:
                lines.append(f"और {len(help.signatures) - 4} रूप")
            if help.parameter:
                lines.append(f"वर्तमान मापदंड — {help.parameter}")
            if help.description:
                lines.append(help.description)
            text.set_text("\n".join(lines))
            text.configure(height=min(8, len(lines) + bool(help.description)))
            if help.url:
                link.configure(command=lambda: webbrowser.open(help.url))
                link.grid()
            else:
                link.grid_remove()
            panel.grid()

        editor.signature_display = display

    def restore_view(self, editor, state):
        editor.unbind("<Map>")
        for axis, move in (("x", editor.xview_moveto), ("y", editor.yview_moveto)):
            position = state.get(axis)
            if isinstance(position, (int, float)) and 0 <= position <= 1:
                move(position)

    def insertion_menu(self, parent, label, entries):
        button = ttk.Menubutton(parent, text=label, state="disabled")
        menu = tk.Menu(button, tearoff=False)
        for index, (name, parts) in enumerate(entries):
            menu.add_command(label=name, columnbreak=index > 0 and index % 18 == 0,
                             command=lambda parts=parts: self.editor.insert_helper(*parts))
        button.configure(menu=menu)
        button.pack(side="left", padx=(0, 6))
        return button

    def create_menu_bar(self):
        self.menu_bar = tk.Menu(self.root, tearoff=False)
        self.menu_items = {}
        self.root.configure(menu=self.menu_bar)
        mac = self.root.tk.call("tk", "windowingsystem") == "aqua"
        modifier = "Command" if mac else "Control"
        accelerator = "⌘" if mac else "Ctrl+"

        def dropdown(label):
            menu = tk.Menu(self.menu_bar, tearoff=False)
            self.menu_bar.add_cascade(label=label, menu=menu)
            return menu

        def add(menu, key, label, command, shortcut=None, hint=""):
            menu.add_command(label=label, command=lambda: self.guard(command), accelerator=hint)
            index = menu.index("end")
            self.menu_items[key] = (menu, index)
            if shortcut:
                def invoke(_event):
                    menu.invoke(index)
                    return "break"
                self.root.bind(shortcut, invoke)

        file_menu = dropdown("फ़ाइल")
        add(file_menu, "new", "नई परियोजना…", self.new_project, f"<{modifier}-n>", accelerator + "N")
        add(file_menu, "open", "परियोजना खोलें…", self.open_project, f"<{modifier}-o>", accelerator + "O")
        file_menu.add_separator()
        add(file_menu, "new_file", "नई फ़ाइल…", self.new_file)
        add(file_menu, "import_file", "फ़ाइल आयात करें…", self.import_file)
        file_menu.add_separator()
        add(file_menu, "save", "वर्तमान फ़ाइल सहेजें", self.save_current, f"<{modifier}-s>", accelerator + "S")
        add(file_menu, "close_tab", "वर्तमान फ़ाइल बंद करें", self.close_tab, f"<{modifier}-w>", accelerator + "W")
        self.selected_file = tk.StringVar(self.root)
        self.file_picker = tk.Menu(file_menu, tearoff=False)
        file_menu.add_cascade(label="फ़ाइल बदलें", menu=self.file_picker)
        self.menu_items["files"] = (file_menu, file_menu.index("end"))
        file_menu.add_separator()
        add(file_menu, "exit", "बंद करें", self.close)

        edit_menu = dropdown("संपादन")
        for key, title, method, shortcut in ACTIONS:
            add(edit_menu, key, title, lambda method=method: language_action(self, method), shortcut)
        for action, label, key in COMMANDS:
            edit_menu.add_command(label=label, accelerator=accelerator + key.upper(),
                                  command=lambda action=action: clipboard_action(self.root.focus_get(), action))

        project_menu = dropdown("परियोजना")
        add(project_menu, "check", "परियोजना जाँचें", self.validate)
        add(project_menu, "language_profile", "रिक्त-सुरक्षा परिवेश…", self.language_profile)
        add(project_menu, "breakpoint", "विराम बिंदु लगाएँ या हटाएँ", self.toggle_breakpoint, "<F9>", "F9")

        android_menu = dropdown("एंड्रॉयड")
        add(android_menu, "export", "एंड्रॉयड निर्यात", lambda: self.start_job("export"))
        add(android_menu, "build", "ऐप बनाएँ", lambda: self.start_job("build"))
        add(android_menu, "rebuild", "ऐप फिर से बनाएँ", lambda: self.start_job("build", force=True))
        add(android_menu, "run", "उपकरण पर चलाएँ", lambda: self.start_job("run"))
        add(android_menu, "android_debug", "उपकरण पर स्रोत डिबगिंग शुरू करें", self.start_debug)
        add(android_menu, "android_debug_rebuild", "फिर से बनाएँ और डिबग करें",
            lambda: self.start_debug(force=True))
        android_menu.add_separator()
        add(android_menu, "stop", "काम रोकें", self.cancel.set)

        web_menu = dropdown("वेब")
        add(web_menu, "web_run", "स्थानीय सर्वर चलाएँ", lambda: self.start_web(True))
        add(web_menu, "web_rebuild", "फिर से बनाएँ और स्थानीय सर्वर चलाएँ", lambda: self.start_web(True, force=True))
        add(web_menu, "web_debug", "स्रोत डिबगिंग शुरू करें", self.start_debug)
        add(web_menu, "web_debug_rebuild", "फिर से बनाएँ और डिबग करें", lambda: self.start_debug(force=True))
        add(web_menu, "web_browser", "ब्राउज़र में खोलें", self.open_web_preview)
        add(web_menu, "web_export", "तैनाती बंडल बनाएँ…", lambda: self.start_web(False))
        add(web_menu, "web_export_rebuild", "तैनाती बंडल फिर से बनाएँ…", lambda: self.start_web(False, force=True))
        add(web_menu, "web_stop", "वेब काम रोकें", self.cancel.set)

        tools_menu = dropdown("औज़ार")
        add(tools_menu, "tools", "औज़ार सेटिंग…", self.settings)
        if self.installed:
            add(tools_menu, "bundled_compiler", "साथ आया भाष कंपाइलर उपयोग करें", self.use_bundled_compiler)
        python_menu = tk.Menu(tools_menu, tearoff=False)
        tools_menu.add_cascade(label="पाइथन परियोजना", menu=python_menu)
        for operation, label in (
            ("setup", "परिवेश तैयार करें…"),
            ("doctor", "परिवेश जाँचें…"),
            ("run", "डेस्कटॉप पर चलाएँ…"),
        ):
            add(python_menu, f"python_{operation}", label,
                lambda operation=operation, label=label: self.start_python(operation, label))
        python_menu.add_separator()
        add(python_menu, "python_stop", "कार्य रोकें", self.cancel.set)
        help_menu = dropdown("सहायता")
        add(help_menu, "library_lookup", "मानक संहिता खोजें…", self.open_reference, "<Control-Shift-L>", "Ctrl+Shift+L")
        add(help_menu, "language_lookup", "शब्द और ढाँचे खोजें…", lambda: self.open_reference("language"))
        for key, title, path in (
            ("book", "हिन्दी प्रोग्रामिंग पुस्तक", "book"),
            ("null_safety_guide", "रिक्त-सुरक्षा सीखें", "tutorial/null-safety"),
            ("language_guide", "नई भाषा सुविधाएँ सीखें", "tutorial/safer-everyday"),
            ("compression_guide", "संपीड़न और C लाइब्रेरी", "tutorial/compression"),
            ("python_guide", "पाइथन के साथ भाष", "docs/python-interop.md"),
        ):
            add(help_menu, key, title, lambda path=path: webbrowser.open("https://github.com/bhashitva/bhash/tree/main/" + path))
        add(help_menu, "help", "भाष यंत्र सहायता", self.help, "<F1>", "F1")
        self.update_menu_state()

    def update_menu_state(self):
        busy = self.worker is not None
        files = self.required_files()
        web = files == WEB_FILES
        ready = all(name in self.buffers for name in files) and not busy
        for key, (menu, index) in self.menu_items.items():
            if key == "python_stop":
                enabled = busy and self.python_running
            elif key == "stop":
                enabled = busy and not web and not self.python_running
            elif key == "web_stop":
                enabled = busy and web and not self.python_running
            elif key == "web_browser":
                enabled = web and busy and self.web_port is not None
            elif key in {"web_run", "web_rebuild", "web_export", "web_export_rebuild", "web_debug", "web_debug_rebuild"}:
                enabled = web and ready
            elif key == "breakpoint":
                enabled = self.can_set_breakpoint(self.active)
            elif key in {"completion", "hover", "definition", "references", "rename", "quick_fix"}:
                enabled = bool(self.active and self.active.endswith(".bhash")) and not busy
            elif key in {"files", "new_file", "import_file"}:
                enabled = self.project is not None
            elif key == "close_tab":
                enabled = self.active is not None
            elif key == "save":
                enabled = self.active is not None and not busy
            elif key == "check":
                enabled = ready
            elif key in {"export", "build", "rebuild", "run", "android_debug", "android_debug_rebuild"}:
                enabled = not web and ready
            else:
                enabled = not busy or key == "exit"
            menu.entryconfigure(index, state="normal" if enabled else "disabled")

    def required_files(self):
        return project_files(self.buffers[CONFIG]) if CONFIG in self.buffers else FILES

    def update_file_picker(self):
        self.file_picker.delete(0, "end")
        for filename in self.required_files():
            self.file_picker.add_radiobutton(
                label=filename, value=filename, variable=self.selected_file,
                command=lambda name=filename: self.guard(lambda: self.select_file(name)),
            )

    def open_reference(self, mode="library"):
        ReferenceWindow(self, mode)
        return "break"

    def invoke_language(self, method):
        self.guard(lambda: language_action(self, method))
        return "break"

    def language_profile(self):
        if not self.project:
            raise StudioError("पहले परियोजना खोलें।")
        window = tk.Toplevel(self.root)
        window.title("रिक्त-सुरक्षा परिवेश")
        window.transient(self.root)
        selected = tk.StringVar(value=project_profile(self.project))
        for value, title in (("legacy", "legacy — मौजूदा भाषा व्यवहार"), ("strict", "strict — रिक्त मानों की जाँच")):
            ttk.Radiobutton(window, text=title, value=value, variable=selected).pack(anchor="w", padx=16, pady=8)
        def save():
            name = "bhash.project"
            path = self.project.file(name)
            text = self.file_text(name) if name in self.editors else self.project.read(name) if path.is_file() else "name=yantra\nsources=.\n"
            if not path.is_file():
                self.project.add_file(name)
            self.select_file(name)
            self.editor.insert_text("1.0", "end-1c", with_profile(text, selected.get()))
            self.save_file(name)
            window.destroy()
            for editor in self.editors.values():
                if editor.source_mode:
                    editor.schedule_syntax()
        ttk.Button(window, text="सहेजें", command=lambda: self.guard(save)).pack(pady=12)

    def guard(self, action):
        try:
            return action()
        except StudioError as error:
            self.log(str(error))
        except (OSError, UnicodeError):
            self.log("फ़ाइल नहीं पढ़ी या सहेजी जा सकी। उसका मार्ग, खाली स्थान और अनुमति जाँचें।")

    def log(self, text):
        self.output.configure(state="normal")
        self.output.insert("end", text + "\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def file_text(self, filename):
        editor = self.editors.get(filename)
        return editor.get("1.0", "end-1c") if editor is not None else self.buffers[filename]

    def select_file(self, filename):
        if not self.project:
            return
        editor = self.editors.get(filename)
        if editor is None:
            if filename not in self.buffers:
                self.project.file(filename)
                try:
                    text = self.project.read(filename)
                except (StudioError, OSError):
                    if "text" not in self.file_states.get(filename, {}):
                        raise
                    text = None
                    self.log(f"मूल फ़ाइल नहीं मिली या पढ़ी नहीं जा सकी। अस्थायी लिखावट खोली गई — {filename}")
                self.buffers[filename] = text
                if text is not None:
                    self.hashes[filename] = digest(text)
            state = self.file_states.get(filename, {})
            if "text" in state and state["text"] != self.buffers[filename]:
                if filename in self.hashes and self.hashes[filename] != state["hash"]:
                    self.log(f"फ़ाइल बाहर से बदली गई है। अस्थायी लिखावट अलग रखी गई — {filename}")
                self.hashes[filename] = state["hash"]
            editor = self.open_tab(filename)
        self.notebook.select(editor.master)
        self.tab_changed()
        editor.focus_set()

    def tab_changed(self, _event=None):
        page = self.notebook.select()
        self.active = next((name for name, editor in self.editors.items() if str(editor.master) == page), None)
        self.selected_file.set(self.active or "")
        for helper in self.helpers:
            helper.configure(state="normal" if self.editor and self.editor.source_mode
                             and self.active not in self.debug_sources else "disabled")
        self.update_menu_state()

    def close_tab(self, filename=None):
        filename = self.active if filename is None else filename
        if filename not in self.editors or self.closing:
            return
        tabs = list(self.editors)
        index = tabs.index(filename)
        tabs.remove(filename)
        active = self.active
        if active == filename:
            active = tabs[min(index, len(tabs) - 1)] if tabs else None
        self.persist_project(tabs, active)
        self.forget_tab(filename, active)

    def forget_tab(self, filename, active=None):
        page = self.editors.pop(filename).master
        self.notebook.forget(page)
        page.destroy()
        if filename not in self.required_files():
            self.buffers.pop(filename)
            self.hashes.pop(filename)
        if active is not None:
            self.notebook.select(self.editors[active].master)
        self.tab_changed()

    def persist_project(self, tabs, active):
        states = self.file_states.copy()
        for name, editor in self.editors.items():
            state = {"cursor": editor.index("insert"), "x": editor.xview()[0], "y": editor.yview()[0]}
            text = self.file_text(name)
            if text != self.buffers[name]:
                state.update(text=text, hash=self.hashes[name])
            if name in tabs or "text" in state:
                states[name] = state
            else:
                states.pop(name, None)
        save_project_session(self.project, tabs, active, states)
        self.file_states = states

    def load(self, project):
        if self.project is not None:
            if self.project.root == project.root:
                return
            self.persist_project(list(self.editors), self.active)
        self.open_workspace(project, [SOURCE], SOURCE)

    def show_project(self, project, snapshot):
        for editor in self.editors.values():
            editor.master.destroy()
        self.editors.clear()
        self.file_states = {}
        self.project = project
        saved_breakpoints = self.guard(lambda: load_breakpoints(project))
        if saved_breakpoints is not None:
            self.breakpoints[project.root] = saved_breakpoints
        self.buffers = snapshot
        self.hashes = {name: digest(text) for name, text in snapshot.items()}
        self.update_file_picker()
        self.update_project_title()
        self.guard(lambda: self.explorer.set_project(project))
        self.tab_changed()

    def restore_session(self):
        try:
            session = load_session(self.session_file)
            if session is None:
                return
            path, tabs, active = session
            folder = LocalPath(path).resolve()
            if not folder.is_dir():
                self.log(f"पिछली परियोजना का फ़ोल्डर नहीं मिला — {path}")
                return
        except (StudioError, OSError, ValueError, RuntimeError) as error:
            message = str(error) if isinstance(error, StudioError) else "पिछली परियोजना का फ़ोल्डर नहीं खोला जा सका।"
            self.log(message)
            return

        self.open_workspace(Project(folder), tabs, active)
        self.log("पिछली परियोजना फिर खोल दी गई।")

    def open_workspace(self, project, tabs, active):
        snapshot = {}
        missing = set()
        try:
            snapshot[CONFIG] = project.read(CONFIG)
        except (StudioError, OSError):
            missing.add(CONFIG)
            self.log(f"पिछली परियोजना की आवश्यक फ़ाइल नहीं खुली — {CONFIG}")
        for filename in project_files(snapshot[CONFIG])[1:] if CONFIG in snapshot else FILES[1:]:
            try:
                snapshot[filename] = project.read(filename)
            except (StudioError, OSError):
                missing.add(filename)
                self.log(f"पिछली परियोजना की आवश्यक फ़ाइल नहीं खुली — {filename}")
        self.show_project(project, snapshot)
        try:
            saved = load_project_session(project)
            if saved is not None:
                tabs, active, self.file_states = saved
        except (StudioError, OSError, ValueError, RuntimeError) as error:
            self.log(str(error))
        for filename in tabs:
            if filename in missing and "text" not in self.file_states.get(filename, {}):
                continue
            try:
                self.select_file(filename)
            except (StudioError, OSError, ValueError, RuntimeError):
                self.log(f"पहले खुली फ़ाइल अब नहीं खोली जा सकी — {filename}")
        selected = active if active in self.editors else next(iter(self.editors), None)
        if selected is not None:
            self.select_file(selected)
        if not missing:
            self.guard(self.refresh_preview)

    def update_project_title(self):
        name = self.project.root.name
        try:
            config = loads(self.buffers.get(CONFIG, ""))
            if isinstance(config, dict) and isinstance(config.get("नाम"), str):
                name = config["नाम"].strip() or name
        except StudioError:
            pass
        self.root.title(f"{APP_NAME} — {name}")

    def new_project(self):
        dialog = Form(self.root, "नई परियोजना", [("name", "ऐप का नाम", "मेरा पहला ऐप"),
                      ("target", "ऐप का प्रकार", "एंड्रॉयड"),
                      ("folder", "नए फ़ोल्डर का नाम", "मेरा-ऐप"),
                      ("directory", "मूल फ़ोल्डर", str(Path.cwd()))],
                      "आगे बढ़ें", paths={"directory": None}, choices={"target": ("एंड्रॉयड", "वेब")})
        self.root.wait_window(dialog)
        if dialog.result:
            folder = dialog.result["folder"]
            if not folder or folder in {".", ".."} or Path(folder).name != folder or any(c in folder for c in "/\\"):
                raise StudioError("नए फ़ोल्डर के लिए केवल उसका नाम लिखें। मूल फ़ोल्डर अलग से चुनें।")
            target = dialog.result["target"]
            profiles = None
            if target == "वेब":
                profiles_dialog = Form(self.root, "वेब तैनाती परिवेश",
                                       [(name, f"{name} का पोर्ट", str(profile["port"]))
                                        for name, profile in DEFAULT_PROFILES.items()],
                                       "परियोजना बनाएँ")
                self.root.wait_window(profiles_dialog)
                if not profiles_dialog.result:
                    return
                try:
                    profiles = {name: {"port": int(value)} for name, value in profiles_dialog.result.items()}
                except ValueError as error:
                    raise StudioError("हर परिवेश के लिए पोर्ट संख्या लिखें।") from error
                validate_profiles(profiles)
            self.load(Project.create(Path(dialog.result["directory"]) / folder, dialog.result["name"],
                                     target, profiles))

    def open_project(self):
        path = choose_path(self.root, f"‘{CONFIG}’ फ़ाइल चुनें", lambda path: path.name == CONFIG)
        if path is not None:
            self.load(Project.open(path))

    def new_file(self, folder=""):
        dialog = Form(self.root, "नई फ़ाइल", [("name", "फ़ाइल का नाम", "")], "बनाएँ")
        self.root.wait_window(dialog)
        if dialog.result:
            filename = dialog.result["name"]
            self.project.add_file(filename, folder=folder)
            self.explorer.refresh(folder)
            self.select_file((Path(folder) / filename).as_posix())

    def new_folder(self, folder=""):
        dialog = Form(self.root, "नया फ़ोल्डर", [("name", "फ़ोल्डर का नाम", "")], "बनाएँ")
        self.root.wait_window(dialog)
        if dialog.result:
            self.project.add_folder(dialog.result["name"], folder)
            self.explorer.refresh(folder)

    def import_file(self, folder=""):
        path = choose_path(self.root, "आयात करने वाली फ़ाइल चुनें", lambda _path: True)
        if path is not None:
            source = LocalPath(path)
            self.project.add_file(source.name, source, folder)
            self.explorer.refresh(folder)
            self.log(f"परियोजना में फ़ाइल की प्रति रखी गई — {source.name}")

    def trash_files(self, names):
        if not self.project or not names or self.closing:
            return
        if self.debug_commands is not None:
            raise StudioError("फ़ाइलें हटाने से पहले डिबग सत्र रोकें।")
        paths = [(name, self.project.file(name)) for name in names]
        for name, path in paths:
            if not path.is_file():
                raise StudioError(f"फ़ाइल नहीं मिली — {name}")
        if not messagebox.askokcancel(
            "फ़ाइलें कूड़ेदान में भेजें",
            f"{len(paths)} चुनी हुई फ़ाइलें कूड़ेदान में भेजें?",
            parent=self.root, default=messagebox.CANCEL,
        ):
            return
        self.persist_project(list(self.editors), self.active)
        count = 0
        breakpoints = self.breakpoints.get(self.project.root, {})
        breakpoints_removed = False
        for name, path in paths:
            try:
                move_to_trash(path)
            except OSError as error:
                self.log(f"फ़ाइल कूड़ेदान में नहीं भेजी जा सकी — {name}\n{error}")
                continue
            count += 1
            if name in self.editors:
                self.forget_tab(name)
            if breakpoints.pop(name, None):
                breakpoints_removed = True
            required = name in self.required_files()
            self.buffers.pop(name, None)
            self.hashes.pop(name, None)
            if "text" not in self.file_states.get(name, {}):
                self.file_states.pop(name, None)
            if required:
                for widget in self.preview.winfo_children():
                    widget.destroy()
        self.explorer.refresh()
        self.update_menu_state()
        if breakpoints_removed:
            self.guard(lambda: save_breakpoints(self.project, breakpoints))
        if count:
            self.persist_project(list(self.editors), self.active)
            self.log(f"{count} फ़ाइलें कूड़ेदान में भेज दी गईं।")

    def cleanup_builds(self, folder=BUILD_DIRECTORY):
        if not self.project or self.closing:
            return
        if self.worker is not None:
            raise StudioError("निर्माण हटाने से पहले चल रहा काम पूरा होने दें या उसे रोकें।")
        project = self.project
        names = project.previous_builds()
        if folder != BUILD_DIRECTORY:
            parent, _, name = folder.rpartition("/")
            names = [name] if parent == BUILD_DIRECTORY and name in names else []
        if not names:
            self.log("हटाने के लिए कोई पूर्व निर्माण नहीं मिला।")
            return
        detail = (f"निर्माण {names[0]} और उसकी सभी फ़ाइलें स्थायी रूप से हटाएँ?"
                  if folder != BUILD_DIRECTORY else f"{len(names)} पूर्व निर्माण और उनकी सभी फ़ाइलें स्थायी रूप से हटाएँ?")
        if not messagebox.askokcancel(
            "पूर्व निर्माण हटाओ", detail,
            parent=self.root, default=messagebox.CANCEL, icon=messagebox.WARNING,
        ):
            return
        prefixes = tuple(f"{BUILD_DIRECTORY}/{name}/" for name in names)
        for filename in list(self.editors):
            if filename.startswith(prefixes):
                self.close_tab(filename)

        def cleanup():
            removed = 0
            for name in names:
                if self.cancel.is_set():
                    break
                try:
                    if project.remove_build(name):
                        removed += 1
                except (OSError, StudioError) as error:
                    self.messages.put(f"निर्माण नहीं हट सका — {name}\n{error}")
            self.messages.put(f"{removed} पूर्व निर्माण हटाए गए।")

        self.start_worker(cleanup)

    def save_current(self):
        if self.active is None:
            raise StudioError("पहले परियोजना की कोई फ़ाइल खोलें।")
        self.save_file(self.active)
        self.log("फ़ाइल सहेज दी गई।")

    def save_file(self, filename):
        text = self.file_text(filename)
        self.hashes[filename] = self.project.save(filename, text, self.hashes[filename])
        self.buffers[filename] = text
        self.file_states.pop(filename, None)
        if filename == CONFIG:
            self.update_project_title()
            self.update_file_picker()

    def save_all(self):
        if not self.project:
            raise StudioError("पहले एक परियोजना खोलें।")
        files = self.required_files()
        for name in files:
            self.save_file(name)
        for name in self.editors:
            if name not in files and self.file_text(name) != self.buffers[name]:
                self.save_file(name)

    def refresh_preview(self, snapshot=None):
        if snapshot is None:
            snapshot = self.project.snapshot()
            snapshot.update((name, self.file_text(name)) for name in self.editors if name in snapshot)
        if project_files(snapshot[CONFIG]) == WEB_FILES:
            config, _ = validate_web(snapshot)
            for widget in self.preview.winfo_children():
                widget.destroy()
            ttk.Label(self.preview, text=config["नाम"], wraplength=350).pack(anchor="w")
            ttk.Label(self.preview, text="पूर्वावलोकन के लिए वेब मेनू से स्थानीय सर्वर चलाएँ।",
                      wraplength=350).pack(anchor="w", pady=8)
            return
        _, screen = validate_snapshot(snapshot)
        for widget in self.preview.winfo_children():
            widget.destroy()
        tk.Label(self.preview, text=screen.title, font=("Nirmala UI", 18, "bold"), bg="white", wraplength=350).pack(anchor="w", pady=(0, 18))

        def render(node, parent, side="top"):
            if node.children or node.kind in {"स्तंभ", "पंक्ति"}:
                frame = tk.Frame(parent, bg="white")
                frame.pack(side=side, anchor="nw", padx=4, pady=4)
                for child in node.children:
                    render(child, frame, "left" if node.kind == "पंक्ति" else "top")
            elif node.kind == "पाठ":
                tk.Label(parent, text=node.text, font=("Nirmala UI", 13), bg="white", wraplength=330).pack(side=side, anchor="w", pady=8)
            elif node.kind == "प्रविष्टि":
                field = tk.Frame(parent, bg="white")
                field.pack(side=side, anchor="w", pady=8)
                ttk.Label(field, text=node.text).pack(anchor="w")
                entry = ttk.Entry(field, font=("Nirmala UI", 13))
                enable_clipboard(entry)
                entry.insert(0, node.initial)
                entry.configure(state="readonly")
                entry.pack(anchor="w")
            else:
                ttk.Button(parent, text=node.text, state="disabled").pack(side=side, anchor="w", padx=4, pady=8)

        render(screen.content, self.preview)

    def validate(self):
        self.save_all()
        snapshot = self.project.snapshot()
        self.refresh_preview(snapshot)
        if self.required_files() == WEB_FILES:
            self.log("वेब विन्यास और तैनाती परिवेश की जाँच सफल। पूरी भाष जाँच निर्माण में होगी।")
        else:
            self.log("विन्यास, दृश्य और बटन के फलन रूप की जाँच सफल। पूरी भाष जाँच निर्माण में होगी।")
        return snapshot

    def settings(self):
        dialog = Form(self.root, "औज़ार सेटिंग", [("compiler", "आधिकारिक भाष कंपाइलर की जार फ़ाइल", self.tools.compiler),
                      ("java", "जावा कार्यक्रम", self.tools.java),
                      ("sdk", "एंड्रॉयड औज़ार फ़ोल्डर", self.tools.sdk),
                      ("device", "उपकरण की पहचान — वैकल्पिक", self.device),
                      ("debugger", "LLDB डिबग अडैप्टर — वैकल्पिक", self.tools.debugger)],
                      paths={"compiler": jar_file, "java": java_program, "sdk": None,
                             "debugger": lambda path: path.name.lower().startswith(("lldb-dap", "lldb-vscode"))})
        self.root.wait_window(dialog)
        if dialog.result:
            values = dialog.result
            tools = Toolchain(values["compiler"], values["java"], values["sdk"], values["debugger"])
            self.apply_tool_settings(tools, values["device"])

    def use_bundled_compiler(self):
        self.apply_tool_settings(replace(self.tools, compiler=self.bundled_compiler), self.device)

    def apply_tool_settings(self, tools, device):
        override = bool(tools.compiler and Path(tools.compiler) != Path(self.bundled_compiler)) if self.installed else None
        save_settings(self.settings_file, tools, device, compiler_override=override)
        self.tools = tools
        self.device = device
        for editor in self.editors.values():
            editor.schedule_syntax()
        self.log("औज़ार सेटिंग सहेज दी गई। अगली बार भी यही सेटिंग उपयोग में आएगी।")

    def help(self):
        window = tk.Toplevel(self.root)
        window.title(f"{APP_NAME} सहायता")
        window.transient(self.root)
        window.bind("<Escape>", lambda _event: window.destroy())
        # Use explicit line breaks instead of Tk's native wrapped layout for long Hindi paragraphs.
        text = ReadOnlyText(window, wrap="none", width=80, height=30, font=("Nirmala UI", 12), padx=16, pady=16)
        vertical = ttk.Scrollbar(window, orient="vertical", command=text.yview)
        horizontal = ttk.Scrollbar(window, orient="horizontal", command=text.xview)
        text.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        vertical.pack(side="right", fill="y")
        horizontal.pack(side="bottom", fill="x")
        text.pack(fill="both", expand=True)
        text.set_text("\n\n".join(fill(paragraph, width=76, break_long_words=False, break_on_hyphens=False)
                                  for paragraph in HELP.strip().split("\n\n")))
        text.focus_set()

    def start_python(self, operation, label):
        if self.worker is not None:
            raise StudioError("पहला कार्य पूरा होने दें या उसे रोकें।")
        project_root = self.project.root if self.project else None
        if project_root is not None and (project_root / "bhash.project").is_file():
            root = project_root
        else:
            selected = choose_path(self.root, "bhash.project वाली परियोजना का फ़ोल्डर चुनें")
            if selected is None:
                return
            root = Path(selected)
        if not (root / "bhash.project").is_file():
            raise StudioError("चुने गए फ़ोल्डर में bhash.project फ़ाइल चाहिए।")

        targets = ("jvm", "clr", "native")
        fields = [("target", "निर्माण लक्ष्य", "jvm")]
        paths = {}
        if operation != "run":
            targets += ("wasm-browser",)
            fields.append(("interpreter", "CPython कार्यक्रम — वैकल्पिक", ""))
            paths["interpreter"] = lambda path: path.name.lower().startswith("python")
        dialog = Form(self.root, label, fields, paths=paths, choices={"target": targets})
        self.root.wait_window(dialog)
        if not dialog.result:
            return
        target = dialog.result["target"]
        interpreter = dialog.result.get("interpreter", "") if target != "wasm-browser" else ""
        tools = replace(self.tools, compiler=self.compiler_override) if self.compiler_override else self.tools
        if project_root is not None and root.resolve().is_relative_to(project_root.resolve()):
            self.save_all()

        def work():
            try:
                output = run_python_project(tools, root, operation, target, self.cancel, interpreter)
                self.messages.put(output.rstrip() or "पाइथन कार्य पूरा हुआ।")
            except (StudioError, OSError) as error:
                self.messages.put(str(error))

        self.python_running = True
        self.start_worker(work)

    def start_job(self, operation, *, force=False):
        if self.worker is not None:
            raise StudioError("पहला कार्य पूरा होने दें या उसे रोकें।")
        snapshot = self.validate()
        project = self.project
        tools = replace(self.tools, compiler=self.compiler_override) if self.compiler_override else self.tools
        device = self.device
        def work():
            try:
                result = AndroidTarget(tools).execute(project, snapshot, operation, self.cancel,
                                                      self.messages.put, device, force=force)
                self.messages.put("कार्य पूरा हुआ। निर्माण फ़ोल्डर — " + str(result))
            except StudioError as error:
                self.messages.put(str(error))
            except Exception:
                self.messages.put("कार्य पूरा नहीं हो सका। फ़ाइल मार्ग और औज़ार सेटिंग जाँचें।")
        self.start_worker(work)

    def start_web(self, run, *, force=False):
        if self.worker is not None:
            raise StudioError("पहला कार्य पूरा होने दें या उसे रोकें।")
        snapshot = self.validate()
        _, profiles = validate_web(snapshot)
        project = self.project
        tools = replace(self.tools, compiler=self.compiler_override) if self.compiler_override else self.tools
        profile = "dev"
        if not run:
            dialog = Form(self.root, "तैनाती बंडल", [("profile", "परिवेश", "staging")],
                          "बंडल बनाएँ", choices={"profile": tuple(profiles)})
            self.root.wait_window(dialog)
            if not dialog.result:
                return
            profile = dialog.result["profile"]

        def work():
            target = WebTarget(tools)
            try:
                if run:
                    target.serve(project, snapshot, self.cancel, self.messages.put, self.messages.put, force=force)
                else:
                    bundle = target.build(project, snapshot, profile, self.cancel, self.messages.put, force=force)
                    self.messages.put(f"तैनाती बंडल तैयार है — {bundle}")
            except (StudioError, OSError) as error:
                self.messages.put(str(error))

        self.start_worker(work)

    def open_web_preview(self):
        if self.worker is not None and self.web_port is not None:
            webbrowser.open(f"http://127.0.0.1:{self.web_port}/")

    def mark_debug_lines(self, filename, editor):
        editor.tag_remove("breakpoint", "1.0", "end")
        editor.tag_remove("debug_line", "1.0", "end")
        if self.project:
            for line in self.breakpoints.get(self.project.root, {}).get(filename, ()):
                editor.tag_add("breakpoint", f"{line}.0", f"{line + 1}.0")
        if self.debug_location and self.debug_location[0] == filename:
            line = self.debug_location[1]
            editor.tag_add("debug_line", f"{line}.0", f"{line + 1}.0")

    def can_set_breakpoint(self, filename):
        return bool(self.project and filename and filename.endswith(".bhash")
                    and not filename.startswith(BUILD_DIRECTORY + "/")
                    and (self.debug_commands is None or filename in self.debug_sources))

    def breakpoint_command(self, filename, editor, event):
        if not self.can_set_breakpoint(filename):
            return None
        position = editor.index(f"@{event.x},{event.y}")
        bounds = editor.dlineinfo(position)
        if bounds is None or not bounds[1] <= event.y < bounds[1] + bounds[3]:
            return None
        line = int(position.split(".")[0])
        lines = self.breakpoints.get(self.project.root, {}).get(filename, ())
        label = "विराम बिंदु हटाएँ" if line in lines else "विराम बिंदु लगाएँ"
        return label, lambda: self.guard(lambda: self.toggle_breakpoint(filename, line))

    def toggle_breakpoint(self, filename=None, line=None):
        filename = filename or self.active
        if not self.can_set_breakpoint(filename):
            return
        editor = self.editors[filename]
        if line is None:
            line = int(editor.index("insert").split(".")[0])
        breakpoints = self.breakpoints.get(self.project.root, {}).copy()
        lines = breakpoints.get(filename, set()) ^ {line}
        if lines:
            breakpoints[filename] = lines
        else:
            breakpoints.pop(filename, None)
        save_breakpoints(self.project, breakpoints)
        self.breakpoints[self.project.root] = breakpoints
        self.mark_debug_lines(filename, editor)
        if self.debug_commands is not None:
            self.send_debug("setBreakpoints", None, filename, sorted(lines))

    def show_debug_line(self, filename, line):
        previous = self.debug_location
        self.debug_location = (filename, line)
        if previous and previous[0] in self.editors:
            self.mark_debug_lines(previous[0], self.editors[previous[0]])
        self.select_file(filename)
        editor = self.editors[filename]
        self.mark_debug_lines(filename, editor)
        editor.mark_set("insert", f"{line}.0")
        editor.see(f"{line}.0")

    def send_debug(self, command, stop_id, *arguments):
        if self.debug_commands is not None:
            self.debug_commands.put((command, stop_id, arguments))

    def edit_debug_variable(self, stop_id, node, reference, variable):
        dialog = Form(self.root, "डिबग मान बदलें", [("value", variable["name"],
                      variable.get("value", ""))], "मान बदलें")
        self.root.wait_window(dialog)
        if dialog.result and stop_id == self.debug_view.stop_id:
            value = scalar_value(variable, dialog.result["value"])
            if value is None:
                self.log("चर के प्रकार के अनुसार संख्या, सत्य या असत्य लिखें।")
            else:
                self.send_debug("setVariable", stop_id, node, reference, variable, value)

    def start_debug(self, *, force=False):
        if self.worker is not None:
            raise StudioError("पहला कार्य पूरा होने दें या उसे रोकें।")
        adapter = adapter_path(self.tools.debugger)
        snapshot = self.validate()
        web = self.required_files() == WEB_FILES
        port = validate_web(snapshot)[1]["dev"]["port"] if web else None
        project = self.project
        tools = replace(self.tools, compiler=self.compiler_override) if self.compiler_override else self.tools
        self.debug_commands = queue.Queue()
        commands = self.debug_commands
        self.debug_sources = {name for name in snapshot if name.endswith(".bhash")}
        breakpoints = {name: sorted(lines) for name, lines in self.breakpoints.get(project.root, {}).items()
                       if name in self.debug_sources and lines}
        for name, editor in self.editors.items():
            if name in self.debug_sources:
                editor.configure(state="disabled")
        self.preview.pack_forget()
        self.debug_view.reset("डिबग निर्माण चल रहा है…")
        self.debug_view.pack(fill="both", expand=True, padx=12, pady=6)
        self.tab_changed()

        def work():
            try:
                if not web:
                    debug_android(tools, project, snapshot, adapter, self.device, self.cancel,
                                  self.messages.put, self.messages.put, breakpoints, commands, force=force)
                    return
                target = WebTarget(tools)
                executable = target.build(project, snapshot, "dev", self.cancel, self.messages.put, debug=True, force=force)
                debugger = WebDebugger(executable, executable.parent.parent / "src", adapter,
                                       target.local_arguments(project, port, "debug"), port, breakpoints,
                                       self.cancel, self.messages.put)
                debugger.commands = commands
                debugger.run()
            except (StudioError, OSError) as error:
                self.messages.put(str(error))

        self.start_worker(work)

    def debug_event(self, event):
        if event.kind == "output":
            self.log(event.value.rstrip())
        elif event.kind == "ready":
            self.web_port = event.value
            self.log(f"डिबग सर्वर तैयार है — http://127.0.0.1:{self.web_port}/")
            self.update_menu_state()
        elif event.kind == "running":
            self.debug_location = None
            for filename, editor in self.editors.items():
                self.mark_debug_lines(filename, editor)
            self.debug_view.reset("डिबग सत्र चल रहा है")
        elif event.kind == "stopped":
            self.debug_view.stopped(*event.value)
        elif event.kind == "scopes":
            self.debug_view.show_scopes(*event.value)
        elif event.kind == "variables":
            self.debug_view.show_variables(*event.value)
        elif event.kind == "edited":
            self.debug_view.edited(*event.value)
        elif event.kind == "idle":
            self.debug_view.update_buttons()

    def finish_debug(self):
        self.debug_commands = None
        self.debug_location = None
        for filename, editor in self.editors.items():
            if filename in self.debug_sources:
                if not self.closing:
                    editor.configure(state="normal")
                self.mark_debug_lines(filename, editor)
        self.debug_sources.clear()
        self.debug_view.reset("डिबग सत्र समाप्त")
        self.debug_view.pack_forget()
        self.preview.pack(fill="both", expand=True, padx=(12, 0), pady=6)
        self.tab_changed()

    def start_worker(self, action):
        self.cancel.clear()

        def work():
            try:
                action()
            finally:
                self.messages.put(None)

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self.update_menu_state()

    def poll(self):
        self.root.after_cancel(self.poll_timer)
        try:
            while True:
                message = self.messages.get_nowait()
                if message is None:
                    self.worker = None
                    self.python_running = False
                    self.web_port = None
                    if self.debug_commands is not None:
                        self.finish_debug()
                    self.update_menu_state()
                    self.guard(self.explorer.refresh)
                elif isinstance(message, int):
                    self.web_port = message
                    self.update_menu_state()
                elif isinstance(message, DebugEvent):
                    self.guard(lambda: self.debug_event(message))
                else:
                    self.log(message)
        except queue.Empty:
            pass
        if self.closing and (not self.worker or not self.worker.is_alive()):
            self.root.destroy()
            return
        self.poll_timer = self.root.after(100, self.poll)

    def stop_polling(self, event):
        if event.widget is self.root:
            self.root.after_cancel(self.poll_timer)
            self.syntax_pool.shutdown(wait=False, cancel_futures=True)
            self.signature_pool.submit(self.language_server.close)
            self.signature_pool.shutdown(wait=False)

    def close(self):
        if self.closing:
            return
        if self.project is not None:
            try:
                self.persist_project(list(self.editors), self.active)
                save_session(self.session_file, self.project.root, self.editors, self.active)
            except (StudioError, OSError, ValueError, RuntimeError) as error:
                self.log(str(error))
                return
        self.closing = True
        for editor in self.editors.values():
            editor.configure(state="disabled")
        self.cancel.set()


def main():
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--project", help="परियोजना फ़ोल्डर")
    parser.add_argument("--compiler", help="भाष कंपाइलर की जार फ़ाइल")
    options = parser.parse_args()
    root = tk.Tk()
    studio = Studio(root, compiler_override=options.compiler)
    if options.project:
        studio.guard(lambda: studio.load(Project.open(options.project)))
    else:
        studio.restore_session()
    root.mainloop()
