# goodreads-exporter
## What?
Simple script to export goodreads data as csv.

## Why?
Doesn't goodreads already have csv export?

yes...but it has a known bug for about 4 years where it fails to export the read date, and it seems like the staff have no plans to fix it. I've also noticed that emojis seem to cause reviews to be truncated.

## How to Run
1. Make a python env with the requirements:
   ```bash
   pip install -r requirements.txt
   ```
2. Run the exporter with your Goodreads User ID or Profile URL:
   ```bash
   # Using User ID
   python exporter.py 12345678

   # Using Profile URL
   python exporter.py https://www.goodreads.com/user/show/12345678-some-user
   ```

By default, this creates a CSV file named `{user_id}.csv` (e.g., `12345678.csv`).

You can specify a custom output file:
```bash
python exporter.py 12345678 -o my_books.csv
```

## Known Limitations
This isn't meant to fully replace the goodreads exporter, just fill in the data that it misses.
- Since you aren't logged it, it won't export private notes.

This was mostly just a quick script to make sure I had dates backed up, but if there is demand for more functionality feel free to leave an issue.
