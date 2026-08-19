#!/usr/bin/env python3

import argparse
import csv
import json
import pickle
from collections import defaultdict
from pathlib import Path


DEFAULT_METADATA = Path('researcher_titles.json')
DEFAULT_OUTPUT = Path('top_authors_sys_pl_rankings.md')
DEFAULT_PUBLICATIONS = Path('pickle/pubs-sys_pl.pickle')
DEFAULT_AFFILIATIONS = Path('pickle/affiliations.pickle')
DEFAULT_CSRANKINGS = Path('csrankings.csv')
SOURCE_URL = 'https://nebelwelt.net/pubstats/top-authors-sys_pl.html'


def normalize_csrankings_name(name):
    if '[' in name:
        return name[:name.find('[') - 1]
    return name


def load_faculty(csrankings_path):
    faculty = {}
    with csrankings_path.open(newline='') as csv_file:
        for row in csv.reader(csv_file):
            if not row or row[0] in ('alias', 'name'):
                continue
            faculty[normalize_csrankings_name(row[0])] = row[1]
    return faculty


def load_metadata(metadata_path):
    with metadata_path.open() as metadata_file:
        database = json.load(metadata_file)
    if database.get('schema_version') != 1:
        raise ValueError('Unsupported researcher metadata schema')
    return database['researchers']


def aggregate_authors(publications, faculty, dblp_affiliations):
    totals = defaultdict(int)
    yearly_totals = defaultdict(lambda: defaultdict(int))
    yearly_relative = defaultdict(lambda: defaultdict(float))

    for publication in publications:
        senior_authors = sum(name in faculty for name in publication.authors)
        relative_denominator = senior_authors or len(publication.authors)
        if relative_denominator == 0:
            continue
        for name in publication.authors:
            totals[name] += 1
            yearly_totals[name][publication.year] += 1
            yearly_relative[name][publication.year] += 1 / relative_denominator

    eligible = [
        name for name, total in totals.items()
        if total > 2 and name in faculty
    ]
    current_year = max(year for name in eligible for year in yearly_totals[name])
    first_recent_year = current_year - 4
    rankings = []
    for name in eligible:
        recent = sum(
            count for year, count in yearly_totals[name].items()
            if year >= first_recent_year
        )
        rel5 = sum(
            count for year, count in yearly_relative[name].items()
            if year >= first_recent_year
        )
        rankings.append({
            'name': name,
            'affiliation': (
                faculty.get(name)
                or dblp_affiliations.get(name, ('', '', ''))[0]
            ),
            'total': totals[name],
            'recent': recent,
            'rel5': rel5,
        })

    rankings.sort(key=lambda row: (
        -float(f'{row["rel5"]:.2f}'),
        -row['recent'],
        row['name'],
    ))
    return rankings, first_recent_year, current_year


def markdown_text(value):
    return str(value).replace('|', r'\|').replace('\n', ' ')


def render_markdown(rankings, metadata, first_year, current_year):
    lines = [
        '# PL Publication Rankings',
        '',
        f'Source: [{SOURCE_URL}]({SOURCE_URL})',
        '',
        ('Generated from the local PL publication data. Ranking candidates are '
         'limited to the local CSRankings faculty roster. Job titles link to '
         'the webpage where the title was verified.'),
        '',
        '## Top 50 by relative publication count in the last 5 years',
        '',
        (f'Sorted by the `Rel5` column descending, then by `{first_year % 100:02d}-'
         f'{current_year % 100:02d}` descending, then by name.'),
        '',
        (f'| Rank | Name | Affiliation | Title | Total | '
         f'{first_year % 100:02d}-{current_year % 100:02d} | Rel5 |'),
        '| ---: | --- | --- | --- | ---: | ---: | ---: |',
    ]

    for rank, row in enumerate(rankings[:50], 1):
        researcher = metadata.get(row['name'], {})
        affiliation = researcher.get('affiliation') or row['affiliation'] or 'N/A'
        title = researcher.get('job_title')
        evidence_url = researcher.get('evidence_url')
        if title and evidence_url:
            title_cell = f'[{markdown_text(title)}]({evidence_url})'
        else:
            title_cell = 'N/A'
        lines.append(
            f'| {rank} | {markdown_text(row["name"])} | '
            f'{markdown_text(affiliation)} | {title_cell} | {row["total"]} | '
            f'{row["recent"]} | {row["rel5"]:.2f} |'
        )

    return '\n'.join(lines) + '\n'


def parse_args():
    parser = argparse.ArgumentParser(
        description='Build the top-50 PL researcher ranking by Rel5 score.'
    )
    parser.add_argument('--metadata', type=Path, default=DEFAULT_METADATA)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--publications', type=Path, default=DEFAULT_PUBLICATIONS)
    parser.add_argument('--affiliations', type=Path, default=DEFAULT_AFFILIATIONS)
    parser.add_argument('--csrankings', type=Path, default=DEFAULT_CSRANKINGS)
    return parser.parse_args()


def main():
    args = parse_args()
    faculty = load_faculty(args.csrankings)
    metadata = load_metadata(args.metadata)
    with args.publications.open('rb') as publications_file:
        publications = pickle.load(publications_file)
    with args.affiliations.open('rb') as affiliations_file:
        dblp_affiliations = pickle.load(affiliations_file)
    rankings, first_year, current_year = aggregate_authors(
        publications,
        faculty,
        dblp_affiliations,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        render_markdown(rankings, metadata, first_year, current_year),
        encoding='utf-8',
    )


if __name__ == '__main__':
    main()
