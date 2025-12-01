import argparse
import csv
import re
import signal
import sys
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from dateutil import parser
from tqdm import tqdm

BASE_URL = "https://www.goodreads.com/review/list/{}?page={}&per_page=100&print=true&shelf=read&utf8=%E2%9C%93&view=compact"

# TODO: The official goodreads export has these fields, but I haven't mapped them yet
# Book Id
# Author l-f
# Additional Authors
# Publisher
# Binding
# Bookshelves
# Bookshelves with positions
# Exclusive Shelf
# Spoiler
# Private Notes

FIELDS = {
    # "name to print": "value in html"
    "Title": "field title",
    "Author": "field author",
    "My Rating": "field rating",
    "Average Rating": "field avg_rating",
    "Num Ratings": "field num_ratings",
    "Date Started": "field date_started",
    "Date Read": "field date_read",
    "Date Added": "field date_added",
    "Original Publication Year": "field date_pub",
    "Year Published": "field date_pub_edition",
    "Number of Pages": "field num_pages",
    # "Shelves": "field shelves", # this isn't working
    # "Notes": "field notes",
    "ISBN": "field isbn",
    "ISBN13": "field isbn13",
    "Asin": "field asin",
    "Read Count": "field read_count",
    "Comments": "field comments",
    "My Review": "field review",
}

RATING_MAPPER = {
    "did not like it": "1",
    "it was ok": "2",
    "liked it": "3",
    "really liked it": "4",
    "it was amazing": "5",
}


def extract_user_id(user_input: str) -> int:
    """
    Extract user ID from either a Goodreads URL or a plain user ID.

    Supports:
    - Plain user ID: "3180601"
    - User profile URL: "https://www.goodreads.com/user/show/3180601"
    - User profile URL with name: "https://www.goodreads.com/user/show/3180601-greg-randall"
    - User profile URL with query params: "https://www.goodreads.com/user/show/3180601?ref=nav_profile_l"

    Args:
        user_input: Either a user ID or a Goodreads URL

    Returns:
        The extracted user ID as an integer

    Raises:
        ValueError: If user ID cannot be extracted
    """
    # Check if it's already a plain user ID
    if user_input.isdigit():
        return int(user_input)

    # Try to extract from URL pattern: /user/show/ID or /user/show/ID-name
    match = re.search(r'/user/show/(\d+)', user_input)
    if match:
        return int(match.group(1))

    # If no match found, try to see if there are any digits at all
    raise ValueError(f"Could not extract user ID from: {user_input}")


def get_last_page(user_id: int) -> int:
    """this finds the number of pages a user needs to extract"""

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }
    response = requests.get(BASE_URL.format(user_id, 1), headers=headers)
    soup = BeautifulSoup(response.content, "html.parser")

    # Look for pagination - try reviewPagination id first
    pagination = soup.find("div", id="reviewPagination")
    if not pagination:
        pagination = soup.find("div", class_="pagination")

    if not pagination:
        return 1

    # Get all links and em tags (em contains current page)
    links = pagination.find_all("a")
    em_tags = pagination.find_all("em", class_="current")

    last_page = 1

    # Check current page
    if em_tags:
        try:
            current_text = em_tags[0].get_text(strip=True)
            if current_text.isdigit():
                last_page = max(last_page, int(current_text))
        except Exception:
            pass

    # Check all page links
    if links:
        for link in links:
            page_text = link.get_text(strip=True)
            # Skip "next" and "previous" links
            if page_text.lower() in ["next »", "« previous", "next", "previous"]:
                continue
            if page_text.isdigit():
                last_page = max(last_page, int(page_text))

    return last_page


def date_reformatter(date_str: str) -> str:
    try:
        date_obj = parser.parse(date_str)
        return date_obj.strftime("%Y/%m/%d")
    except ValueError:  # If parsing fails
        return None


def clean_number(value: str) -> str:
    """Remove commas from numbers like '69,214' -> '69214'."""
    if value:
        return value.replace(",", "")
    return value


def clean_pages(value: str) -> str:
    """Clean page numbers: '1,360pp' -> '1360', '208pp' -> '208'."""
    if value:
        # Remove 'pp' and commas
        return value.replace("pp", "").replace(",", "").strip()
    return value


def extract_date_read(div: BeautifulSoup) -> str:
    """
    finds the date if it exists and converts it to the same format
    as the official goodreads export YYYY/MM/DD
    """
    span = div.find("span", class_="date_read_value")
    if span:
        date_str = span.get_text(strip=True)
        return date_reformatter(date_str)
    else:
        return None


def extract_title(div: BeautifulSoup) -> str:
    return div.a.contents[0].strip()


def extract_review(div: BeautifulSoup) -> str:
    spans = div.find_all("span")
    if len(spans) > 1:
        return spans[1].get_text(strip=True)
    else:
        return spans[0].get_text(strip=True)


def extract_rating(div: BeautifulSoup) -> str:
    span = div.find("span", class_="staticStars")
    if span and span.get("title"):
        value = span.get("title")
    else:
        value = div.get_text(strip=True)
    return RATING_MAPPER.get(value, value)


def extract_field(row: BeautifulSoup, field_class: str) -> str:
    """Extracts the value of a desired field based on its type."""
    try:
        div = row.find("td", class_=field_class).div

        # these fields needs some custom processing
        wierd_field_to_extractor_mapping = {
            "field date_read": extract_date_read,
            "field title": extract_title,
            "field review": extract_review,
            "field rating": extract_rating,
        }

        if field_class in wierd_field_to_extractor_mapping:
            # process the wierd fields
            return wierd_field_to_extractor_mapping[field_class](div)
        else:
            # process the rest
            value = div.get_text(strip=True)
            if "date" in field_class:
                value = date_reformatter(value)
            elif field_class == "field num_ratings":
                value = clean_number(value)
            elif field_class == "field num_pages":
                value = clean_pages(value)
            return value
    except (AttributeError, TypeError):
        return None


def get_book_data(user_id: int, page_number: int) -> list:
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }
    response = requests.get(BASE_URL.format(user_id, page_number), headers=headers)
    soup = BeautifulSoup(response.content, "html.parser")

    books = []

    # Find all rows with book data
    rows = soup.find_all("tr", class_="bookalike review")

    for row in rows:
        book = {}
        for field, class_name in FIELDS.items():
            book[field] = extract_field(row, class_name)
        books.append(book)

    return books


def save_to_csv(books: list[dict[str, str]], filename: str) -> None:
    """Save books to CSV file."""
    with open(filename, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(FIELDS.keys()))
        writer.writeheader()
        for book in books:
            writer.writerow(book)


def export_user_books(user_id: int, output_path: str = None, show_progress: bool = True) -> str:
    """
    Export all books for a given user to CSV.

    Args:
        user_id: The Goodreads user ID to export
        output_path: Optional path for output CSV. Defaults to {user_id}.csv
        show_progress: Whether to show progress bar (default: True)

    Returns:
        Path to the created CSV file
    """
    if output_path is None:
        output_path = f"{user_id}.csv"

    all_books = []
    last_page = get_last_page(user_id)

    # Use tqdm for progress bar if enabled
    page_range = range(1, last_page + 1)
    if show_progress:
        page_range = tqdm(page_range, desc=f"Scraping user {user_id}", unit="page")

    try:
        for i in page_range:
            all_books.extend(get_book_data(user_id, i))
    except KeyboardInterrupt:
        if show_progress:
            page_range.close()
        print(f"\n\nInterrupted! Saving {len(all_books)} books scraped so far to {output_path}...")
        if all_books:
            save_to_csv(all_books, output_path)
            print(f"Partial export saved to {output_path}")
        raise

    save_to_csv(all_books, output_path)
    return output_path


def main():
    """Command-line interface for the exporter."""
    parser = argparse.ArgumentParser(
        description="Export Goodreads user book data to CSV",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Export user 12345 to default location (12345.csv)
  python exporter.py 12345

  # Export user 12345 to specific file
  python exporter.py 12345 -o /path/to/output.csv

  # Export user 12345 to user_data directory
  python exporter.py 12345 -o user_data/12345.csv
        """
    )

    parser.add_argument(
        "user_id",
        type=str,
        help="Goodreads user ID or profile URL (e.g., '3180601' or 'https://www.goodreads.com/user/show/3180601-greg-randall')"
    )

    parser.add_argument(
        "-o", "--output",
        type=str,
        default=None,
        help="Output CSV file path (default: {user_id}.csv)"
    )

    args = parser.parse_args()

    try:
        # Extract user ID from URL or plain ID
        user_id = extract_user_id(args.user_id)
        output_file = export_user_books(user_id, args.output, show_progress=True)
        print(f"Successfully exported user {user_id} to {output_file}")
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n\nExport cancelled by user.")
        sys.exit(130)  # Standard exit code for SIGINT
    except Exception as e:
        print(f"Error exporting user {args.user_id}: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
