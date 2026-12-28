# MCP File System Server

MCP server providing file system operations. Supports navigation, reading,
writing, analyzing files and command execution.

## Configuration

The server is configured with environment variables:

* `MCP_FS_ROOTS` (required) - Directories that the tools may access, separated
  with `:` (`;` on Windows). Paths outside of these directories are rejected,
  including those reached via `..` or symlinks. If it's not set, all file
  operations are refused.
* `MCP_FS_ALLOW_SHELL` - Set to `1` to enable `shell_command`. Off by default
  because **shell commands are not confined to `MCP_FS_ROOTS`**.

For example:

```
mcp install server.py -v MCP_FS_ROOTS=~/projects:~/notes
```

This limits what the tools can be asked to do, it's not an OS-level sandbox. In
particular, `ruff_check` and `ruff_format` use the ruff configuration of the
project, which can refer to paths outside of `MCP_FS_ROOTS` (e.g. `extend` or
`cache-dir`).

## Tools

### File and Directory Operations
* `ls(path)` - List directory contents
* `cd(path)` - Change working directory (supports home directory expansion with ~)
* `read_file(path)` - Read file contents
* `write_file(path, content)` - Write content to a file
* `mkdir(path)` - Create directory
* `rm(path)` - Remove file or empty directory
* `rmdir(path)` - Remove directory and contents recursively  
* `cp(src, dst)` - Copy file or directory
* `mv(src, dst)` - Move file or directory

### Editing and Searching
* `edit_file(path, changes)` - Apply multiple search/replace operations to a
  file, where changes is a list of (search_text, replace_text) tuples
* `grep(pattern, path)` - Search for regex pattern in file(s)

### Analysis
* `summary(path)` - Generate summary of Python (.py) and Markdown (.md) files:
  - Python: Lists functions and classes
  - Markdown: Lists headers (lines starting with #)

### Batch Operations
* `read_files(paths)` - Read multiple files, returns dict mapping paths to contents
* `summarize(paths)` - Generate summaries for multiple files, returns dict mapping paths to summaries

### Project Navigation
* `work_on(path)` - Change to directory, list its contents, and get the notes from CLAUDE.md.
  Useful for getting familiar with a project at the start of a chat

### Code Quality
* `ruff_check(paths)` - Run ruff linter on specified files
* `ruff_format(paths)` - Format files using ruff

### Command Execution
Only available if `MCP_FS_ALLOW_SHELL=1` is set (see Configuration).

* `shell_command(command, args=None, cmdline=None, timeout=30)` - Run shell commands and capture their output
  > **⚠️ Security Warning**: This tool allows arbitrary command execution on the host system. Always inspect and validate commands before allowing them to run, especially if the input source is untrusted.
