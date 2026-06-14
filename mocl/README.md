# MOCL

A Python library for parsing and creating MOCL.

## Installation

To install the latest release on [PyPI](https://pypi.org/project/mocl/),
simply run:

    pip install mocl

Or to install the latest development version, run:

    git clone https://github.com/Shadowmachete/mocl.git
    cd mocl
    idk how to install with uv

## Tutorial

*mocl.loads* takes in a string containing MOCL-formatted data and
returns a dictionary containing the parsed data.

``` pycon
>>> import mocl
>>> mocl_string = """
... # Sample MOCL config file
... # Example shown is for a speech recognition model training config
...
... name = "asr_model_finetuning",
...
... model {
...   sample_rate = 16000,
...   compute_eval_loss = true,
...
...   train_ds {
...     manifest_filepath = "data/train_manifest.json",
...     sample_rate = model.sample_rate, // example of accessing value by path
...
...     batch_size = 32,
...     num_workers = 16,
...     max_duration = 47.0,
...     min_duration = 0.1,
...   },
...
...   ; these are all valid comments, i dont care
...   val_ds {
...     manifest_filepath = "data/val_manifest.json",
...     sample_rate = model.sample_rate,
... 
...     batch_size = model.train_ds.batch_size,
...     num_workers = model.train_ds.batch_size / 2,
...   },
... },
...
... trainer {
...   accelerator = "gpu",
...   max_epochs = 20,
...   logger = false,
...
...   save_dir = "runs/" + name,
... },
... """
>>> parsed_mocl = mocl.loads(mocl_string)
```

*mocl.dumps* takes a dictionary and returns a string containing the
corresponding MOCL-formatted data.

``` pycon
>>> new_mocl_string = mocl.dumps(parsed_mocl)
>>> print(new_mocl_string)
TODO
```

*mocl.load* takes a file descripter and loads the contents of the
MOCL-formatted file into a dictionary.

*mocl.dump* takes a dictionary and file descripter and writes the
MOCL-formatted data to that file.
