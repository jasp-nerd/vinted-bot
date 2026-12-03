"""The optional AI verdict: is this listing what the buyer wants, and is it a good deal?

Off until someone connects a model in Settings and writes a wish on a search. Alerts never
wait for it except in a search's gate mode, and then for a few seconds at most: the engine
sends first and adds the verdict when it arrives (engine/ai.py), through `AiService`
(service.py), which never raises. prompts.py holds the prompt; config.py the providers the
dashboard offers; hub.py the one connection the running app uses.
"""
