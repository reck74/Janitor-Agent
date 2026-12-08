"""Proyectos: cada subcarpeta de la carpeta que elige el usuario es un proyecto.

Plan: ``docs/janitor/plans/proyectos.md`` (fase F8). La lista se lee del disco cada
vez; lo único que Janitor guarda es el estado local de la instalación.

Módulos:

- ``estado``: ``<raíz>/proyectos.yaml``, uno para toda la instalación, con bloqueo.
- ``carpeta``: la lista de proyectos y la validación de un nombre contra el disco.
- ``ficha``: ``<proyecto>/.janitor/proyecto.yaml``; texto ajeno, solo sugiere.
- ``git``: la rama de un proyecto, leída sin ejecutar nada del repositorio.
- ``adopcion``: aceptar la ficha de un proyecto, detectar que cambió y retirarla.
- ``instrucciones``: qué archivos (``AGENTS.md`` y similares) cargará el motor en un proyecto.
- ``equipo``: los agentes que trabajan en un proyecto, cada uno con su rol.
- ``contexto``: la ficha de un proyecto adoptado como sección del prompt del agente.
- ``sesiones``: las sesiones abiertas en un proyecto, de todos los agentes.
- ``reflejo``: un proyecto adoptado anotado también en la lista de proyectos de upstream del agente.
- ``tareas``: la lista de tareas de un proyecto adoptado; se guarda fuera del kanban y nadie la ejecuta.
- ``skills``: las skills del repositorio de un proyecto adoptado, servidas desde una copia aprobada.
- ``preferencias``: obrero preferido, instrucciones y topes de obreros de un proyecto adoptado.
- ``texto``: qué caracteres de un proyecto ajeno se pueden enseñar.
- ``archivos``: lectura acotada de lo que hay dentro de un proyecto (ni enlaces ni FIFO).
"""
