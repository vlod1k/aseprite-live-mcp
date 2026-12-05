# Third-party notices and provenance

Original Python/Lua/skill code is distributed under the project MIT LICENSE,
selected by the repository owner on 5 December 2026. No source code from the
four MCP implementations reviewed in RESEARCH.md was copied into this project.
Their API/workflow comparisons are research, not vendored implementation.

Runtime dependencies are separately installed from the pinned lock; their own
license files remain in their installed distributions. The release wheel does
not vendor dependency source or executable files. MCP SDK, Pydantic, websockets,
Pillow and transitive dependencies retain their respective upstream licenses.
Use the installed distribution metadata for the exact locked versions/notices.

Aseprite is separate, licensed software. Neither its binary nor its source is
included. The official Aseprite API documentation informed original integration
code; native capabilities were checked with probes/tests. Aseprite ownership,
trademarks and license remain with their respective holders.
