# bag_recorder

Interactive ROS bag recorder for ROS 1 and ROS 2.

## ✨ Features

- **Interactive Topic Selection**: Choose topics to record with a scrollable checklist interface
- **ROS 2 Parameter Recording**: Select nodes in the Parameters tab and save their parameters as YAML
- **ROS 1 & ROS 2 Support**: Automatically detects your ROS version and uses the appropriate commands
- **Topic Filtering**: Excludes common system topics (`/rosout`, `/rosout_agg`, `/parameter_events`) by default
- **Selection Memory**: Remembers your last selection (including process indices) for faster setup on subsequent runs
- **Per-Process Grouping**: Assign topics to different record processes with left/right keys
- **ROS 2 Bag Merging**: Merge per-process ROS 2 bag directories back into a single bag with `merge-bag`

## 📋 Requirements

- ROS 1 or ROS 2
- [uv](https://docs.astral.sh/uv/getting-started/installation/) - Modern Python package and project manager

## ⚡ Quick Start

```bash
uv tool install git+https://github.com/mitukou1109/bag_recorder
record-bag
```

## 📖 Usage

### Basic Usage

```bash
record-bag
```

### With Options

Pass additional options to the bag record command:

```bash
record-bag -a -o /path/to/output
```

Use `--suffix` to insert text before the process index:

```bash
record-bag -o /path/to/output --suffix suffix
```

This records to `/path/to/output-suffix-1`, `/path/to/output-suffix-2`, etc.

### Merge ROS 2 Bags

When `record-bag` records topics with multiple process indices, ROS 2 bag directories are created with numeric suffixes such as:

```text
/path/to/output-1
/path/to/output-2
```

Specify a path prefix to merge all ROS 2 bag directories whose names start with that prefix (each must contain `metadata.yaml`):

```bash
merge-bag /path/to/output
```

By default, the merged bag is written to the prefix path (`/path/to/output`) in MCAP format. You can pass ROS 2 output bag options in `key:=value` format (See [here](https://github.com/ros2/rosbag2#converting-bags-merge-split-etc-) for available options):

```bash
merge-bag /path/to/output storage_id:=sqlite3
```

To merge specific bags directly, specify two or more bag paths. The default output is `merged_bag` in the first bag's parent directory; set `uri` to choose a different output path:

```bash
merge-bag /path/to/bag1 /path/to/bag2 uri:=/path/to/merged
```

If you already have an output options YAML file, pass it with `--options-file`:

```bash
merge-bag /path/to/output --options-file /path/to/options.yaml
```

### Interactive Controls

- **Tab**: Switch between Topics and Parameters (ROS 2)
- **↑/↓**: Navigate through the active list
- **Space**: Toggle the current selection
- **←/→**: Change process index for the selected topic
- **Enter**: Start recording
- **Ctrl+C**: Cancel and exit

### Upgrade

To upgrade to the latest version, run:

```bash
uv tool upgrade bag_recorder
```

## 🛠️ Implementation Details

### Process Index

Each checked topic has a process index (shown before the topic name) that determines which `rosbag`/`ros2 bag` process it belongs to.
Topics with the same index are recorded by the same process.

### Bag Naming

When multiple processes are used, the tool ensures unique bag names per process.

- ROS 1 default: `YYYY-MM-DD-HH-MM-SS-{index}.bag`
- ROS 2 default: `rosbag2_YYYY_MM_DD-HH_MM_SS-{index}`
- With `-o`/`-O`: the provided name gets `-{index}` appended

### Bag Merging

- With one bag argument, it searches the prefix path's parent directory for ROS 2 bag directories starting with that prefix. With multiple bag arguments, it merges those directories directly.
- It runs `ros2 bag convert -i <bag-1> -i <bag-2> ... -o <options.yaml>`.
- If `--options-file` is not provided, a temporary output options file is created under `/tmp/bag_recorder.
