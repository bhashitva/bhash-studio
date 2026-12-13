"""Keep the editor's line numbers aligned with Tk's visible text lines."""

import tkinter as tk
import tkinter.font as tkfont


class LineNumbers(tk.Canvas):
    def __init__(self, parent, editor):
        super().__init__(parent, highlightthickness=0, borderwidth=0, background="#edf1f5", takefocus=False)
        self.editor = editor
        self.font = tkfont.Font(self, font=editor.cget("font"))
        self.pending = None
        for event in ("<Configure>", "<Map>", "<<Modified>>"):
            editor.bind(event, self.schedule, add=True)
        for event in ("<Button-4>", "<Button-5>", "<MouseWheel>"):
            self.bind(event, lambda event, sequence=event: self.scroll(event, sequence))
        self.bind("<Destroy>", self.cancel)

    def scroll(self, event, sequence):
        options = {"delta": event.delta} if sequence == "<MouseWheel>" else {}
        self.editor.event_generate(sequence, **options)
        return "break"

    def schedule(self, _event=None):
        if self.pending is None:
            self.pending = self.after_idle(self.draw)

    def cancel(self, _event):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None

    def draw(self):
        self.pending = None
        editor = self.editor
        if not editor.winfo_ismapped():
            return
        last = int(editor.index("end-1c").split(".")[0])
        first = int(editor.index("@0,0").split(".")[0])
        width = self.font.measure("9" * len(str(last))) + 16
        if int(self.cget("width")) != width:
            self.configure(width=width)
        self.delete("all")
        ascent = self.font.metrics("ascent")
        for line in range(first, last + 1):
            bounds = editor.dlineinfo(f"{line}.0")
            if bounds is None:
                break
            _, y, _, _, baseline = bounds
            self.create_text(width - 8, y + baseline - ascent, text=str(line), anchor="ne",
                             font=self.font, fill="#a4252c" if line in editor.diagnostic_lines else "#536276")
