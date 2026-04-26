"""Backend emitters that turn yesAI-IR dicts into target-language source code.

  java   — IR module → Java 21 class (state-machine basic-blocks)
  csharp — IR module → C# 8 class (parallel layout to Java)
  exec_sql  — EXEC SQL ops → JDBC PreparedStatement / cursor flow
  exec_cics — EXEC CICS ops → YesaiCics helper-class calls

Each emitter is a pure function (IR dict → Java/C# string) so they're easy
to unit-test and reuse from custom pipelines.
"""

from .java import emit_module, emit_project  # noqa: F401
from .csharp import emit_module_cs, emit_project_cs  # noqa: F401
