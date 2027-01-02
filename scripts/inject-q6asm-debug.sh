#!/usr/bin/env bash
# Temporary Find X3 audio bringup diagnostics: log ADSP ASM/AFE responses.
set -euo pipefail
KD="${1:?kernel dir}"
python3 - "$KD" <<'PY'
import sys
from pathlib import Path
kd = Path(sys.argv[1])
p = kd / "sound/soc/qcom/qdsp6/q6asm.c"
s = p.read_text()
old = "\t\tcase ASM_SESSION_CMD_RUN_V2:\n\t\t\tclient_event = ASM_CLIENT_EVENT_CMD_RUN_DONE;\n\t\t\tbreak;"
new = ("\t\tcase ASM_SESSION_CMD_RUN_V2:\n"
       "\t\t\tdev_err(ac->dev, \"FINDX3DBG ASM RUN_V2 rsp status=0x%x session=%d\\n\",\n"
       "\t\t\t\tresult->status, ac->session);\n"
       "\t\t\tclient_event = ASM_CLIENT_EVENT_CMD_RUN_DONE;\n"
       "\t\t\tbreak;")
assert old in s, "ASM_SESSION_CMD_RUN_V2 not found"
s = s.replace(old, new, 1)
old2 = "\tcase ASM_DATA_EVENT_WRITE_DONE_V2:\n"
new2 = ("\tcase ASM_DATA_EVENT_WRITE_DONE_V2:\n"
        "\t\tdev_err(ac->dev, \"FINDX3DBG ASM WRITE_DONE_V2 token=0x%x session=%d\\n\",\n"
        "\t\t\thdr->token, session_id);\n")
assert old2 in s, "ASM_DATA_EVENT_WRITE_DONE_V2 not found"
s = s.replace(old2, new2, 1)
old3 = "\tcase ASM_DATA_EVENT_READ_DONE_V2:\n"
new3 = ("\tcase ASM_DATA_EVENT_READ_DONE_V2:\n"
        "\t\tdev_err(ac->dev, \"FINDX3DBG ASM READ_DONE_V2 token=0x%x session=%d\\n\",\n"
        "\t\t\thdr->token, session_id);\n")
assert old3 in s, "ASM_DATA_EVENT_READ_DONE_V2 not found"
s = s.replace(old3, new3, 1)
p.write_text(s)

p2 = kd / "sound/soc/qcom/qdsp6/q6afe.c"
s2 = p2.read_text()
old4 = "\t\tif (res->status) {\n\t\t\tdev_err(afe->dev, \"cmd = 0x%x returned error = 0x%x\\n\",\n\t\t\t\tres->opcode, res->status);\n\t\t}"
new4 = ("\t\tif (res->opcode == AFE_PORT_CMD_DEVICE_START ||\n"
        "\t\t    res->opcode == AFE_PORT_CMD_DEVICE_STOP ||\n"
        "\t\t    res->opcode == AFE_PORT_CMD_SET_PARAM_V2 || res->status)\n"
        "\t\t\tdev_err(afe->dev, \"FINDX3DBG AFE rsp opcode=0x%x status=0x%x token=0x%x\\n\",\n"
        "\t\t\t\tres->opcode, res->status, hdr->token);\n"
        "\t\tif (res->status) {\n\t\t\tdev_err(afe->dev, \"cmd = 0x%x returned error = 0x%x\\n\",\n\t\t\t\tres->opcode, res->status);\n\t\t}")
assert old4 in s2, "AFE APR_BASIC_RSP_RESULT not found"
s2 = s2.replace(old4, new4, 1)
p2.write_text(s2)
print("q6asm/q6afe debug injected")
PY
