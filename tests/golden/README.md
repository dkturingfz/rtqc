# Golden outputs

Reference `fastqc_data.txt` / `summary.txt` produced by **FastQC v0.13.0 (Java)** —
the official release zip (`fastqc_v0.13.0.zip`, GitHub s-andrews/FastQC releases).

How they were generated (for each `tests/fastq/<name>.fastq`):

```sh
fastqc <name>.fastq --outdir <dir> --extract   # Java FastQC v0.13.0
# then copied <name>_fastqc/fastqc_data.txt and summary.txt here
```

`tests/compare_golden.py` compares rtqc's output for the M2 modules
(Basic Statistics, Per base sequence quality, Per sequence quality scores,
Per base sequence content, Per base N content, Sequence Length Distribution)
byte-for-byte against these files. Modules not yet implemented (GC content,
duplication, overrepresented, adapter, per tile, kmer) are ignored on the golden side.
