#!/bin/zsh
cd -- "${0:A:h}" || exit 1
print 'Cardiac Arrest Detection: http://127.0.0.1:5075/'
print 'Keep this window open while using the project. Press Control-C to stop.'
exec .venv/bin/python -B app.py
