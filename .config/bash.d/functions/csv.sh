###############################################################################
# csv.sh
#
# csv: show a CSV file as a boxed table, columns lined up. Uses sqlite3, so
# quoted fields with commas inside stay whole. The first row is the header.
# Long or wide tables open in less -S (arrow keys scroll sideways, q quits);
# a table that fits on one screen is just printed.
#
# Usage:
#   csv FILE.csv
#   csv FILE.csv "SQL"      the table is named t
#   some-command | csv      read the CSV from a pipe
#
# Examples:
#   csv meters.csv
#   csv meters.csv "select * from t where meter = '4' order by date"
#   csv meters.csv "select meter, count(*) from t group by meter"
###############################################################################

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script is meant to be sourced, not executed directly."
    exit 1
fi

csv() {
    local file="${1:--}" query="${2:-select * from t}"

    if { [ "$file" = "-" ] && [ -t 0 ]; } || { [ "$file" != "-" ] && [ ! -f "$file" ]; }; then
        echo "Usage: csv FILE.csv [\"SQL on table t\"]   (or pipe CSV in)" >&2
        return 1
    fi
    if ! command -v sqlite3 >/dev/null 2>&1; then
        echo "csv: sqlite3 is not installed" >&2
        return 1
    fi

    # Read through stdin so any file name works (spaces, quotes).
    local out
    if [ "$file" = "-" ]; then
        out=$(sqlite3 :memory: -cmd ".mode csv" -cmd ".import /dev/stdin t" -cmd ".mode box" "$query") || return 1
    else
        out=$(sqlite3 :memory: -cmd ".mode csv" -cmd ".import /dev/stdin t" -cmd ".mode box" "$query" < "$file") || return 1
    fi

    if [ -t 1 ]; then
        printf '%s\n' "$out" | less -SFX
    else
        printf '%s\n' "$out"
    fi
}
