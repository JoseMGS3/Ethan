"""Cooperative runtime workers; Tk callbacks are consumed on the UI thread."""
import queue
import sys
import threading


class WorkerGroup:
    def __init__(self):
        self.stop_event = threading.Event()
        self._callbacks = queue.Queue()
        self._threads = []

    def start(self, target):
        worker = threading.Thread(target=target, name=target.__name__, daemon=True)
        self._threads.append(worker)
        worker.start()
        return worker

    def post(self, callback):
        if not self.stop_event.is_set():
            self._callbacks.put(callback)

    def drain(self, on_error, limit=64):
        for _ in range(limit):
            if self.stop_event.is_set():
                return
            try:
                callback = self._callbacks.get_nowait()
            except queue.Empty:
                return
            try:
                callback()
            except Exception:
                on_error(*sys.exc_info())

    def alive(self):
        return any(thread.is_alive() for thread in self._threads)
