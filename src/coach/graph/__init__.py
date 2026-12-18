"""The learning graph: topics the user wants to learn, links between them, and how strong each is.

- persistence: ``coach.store.GraphStore`` (all SQL stays in store.py)
- models: ``Topic``, ``StudySession``, ``LearningGraph``, ``TopicDetail`` in ``coach.domain``
- ``strength``: recent + frequent study = strong, old study fades
- ``tools``: LLM tool definitions + ``handle()`` so the coach can change the graph
- ``api``: JSON API + live events for the graph page (/graph)
"""
