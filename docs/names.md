# The words of memfor

Each word has one meaning, in the commands, the messages and the documents. For the first
steps you need none of them: [the guide](GUIDE.md#from-the-clone-to-the-second-chat) begins
with the clone.

| Word | Meaning |
|---|---|
| Memory | The notes, plans and lists that your chats and runs read and write. It lies in a folder of yours, never in this repository |
| Repository | A git folder with `teams/registry.json`. It holds one or more teams. You meet the word only from the second one on |
| Flat memory, memory of the old kind | The notes lie directly in the folder, there is no `teams/`. It works as it always did, but `memfor` cannot open a chat in it yet |
| Team, team id | A folder `teams/<name>/`. The id is the one line in `teams/<name>/.team-id`; it never changes. The name is a label |
| Harness | The program that talks with the model: Claude Code or Codex |
| Combination | Team, harness and repository, and with them the memory folder and the person |
| Start, start record | One call of `memfor` or `./agentware.sh`, or one nightly visit of a team. The record is the file `~/.memfor/starts/<id>.env`; it says the combination |
| Session | A chat or a run and everything it starts: helpers, hooks, background work, servers, a resumed or compacted conversation. All of it belongs to one memory |
| Handle | Your short name in a memory. It stands in the notes that you write |
| Saved, sent | Saved: in git on this computer. Sent: the server has it too |
| Laid aside, the shelf | Two people changed the same line. The server's text stands in the note, and yours lies whole in `~/.memfor/private/<team id>/aside/`. `agentware kb-git aside` lists it |
| Wall, guard | A wall is held by the operating system or by the harness, whatever the model tries. A guard is a check in memfor's commands and hooks: it stops mistakes, not intent. `memfor status` says which one you have. On Windows it is a guard in this version |

## What lies where

| Place | What it is |
|---|---|
| `~/.memfor/settings.json` | Your repositories, your default team, your harnesses. `memfor setup` writes it. Without this file everything works as it did before `setup` |
| `~/.memfor/starts/`, `~/.memfor/chats/` | The start records, and which chat belongs to which record |
| `~/.memfor/private/<team id>/` | What never leaves this computer: logs of chats and runs, and what is laid aside |
| `~/.memfor/private/.night/` | The log of the nightly job, one for all your memories |
| `~/.memfor/machine` | The number of this computer, only where the system has none, as in many containers |
| `~/.codex/rules/memfor.rules` | The words of memfor that Codex runs without a question. Only with Codex |
| `~/.agentware/config.env` | The settings of saving, sending, search and upkeep |
| Your memory | Notes, plans, lists and the run lines of a team. This is what git saves and sends |

## Examples

One person alone has one memory and types `memfor`. No other word is needed.

`ana` belongs to the teams `ui` and `ops`, both in the repository `work`. `memfor --team ui`
opens a chat with the memory of `ui`, `memfor --team ops` one with that of `ops`, also at
the same moment. If a second repository has a team `ui` too, `memfor --team work/ui` says
which one.
