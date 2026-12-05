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

CI references (not vendored source): actions/checkout v6 commit
`d23441a48e516b6c34aea4fa41551a30e30af803` and actions/setup-python v6 commit
`ece7cb06caefa5fff74198d8649806c4678c61a1`, resolved from their official GitHub
tag refs on5 December2026. Their upstream licenses apply to those separate
actions. The workflow pins execution to these commits; hosted execution is a
separate check from preparing the workflow.
