# -*- coding: utf-8 -*-

"""

Created on Wed Apr 22 18:31:10 2026



@author: chodo

"""



import os

import sys


from rca.ai_agent.knowledge_base import db_loader



from rca.data_preprocessing.timestamps_incidents import ExtractorLog



import json

DEST_KEY = "chunked_destination"

TS_KEY = "mapped_date"

ROW_KEY = "row"

HEADER_KEY = "headers"

ROW_VALS_KEY = "row_values"

SHEET_KEY = "sheet_name"

MATCHES_KEY = "matches"



DESCRIPTION = "description"

TARGET = "target"

ISSUE = "issue"

SHEET_MAP = {

    "EAA-720":{DESCRIPTION:"details +time"

               , TARGET:"Developer's analysis"

               , ISSUE:"Type of NOSS"}

    ,"LOT-710":{DESCRIPTION:"Details and time"

                , TARGET:"TCMS HMI team analysis"

                , ISSUE:"Type of NOSS"}

    ,"CRO-345":{DESCRIPTION:"Details and time"

                , TARGET:"Comments from Developer"

                , ISSUE:"Issue TYPE"}

    }



COVERAGE_FILE = "coverage_by_incident.json"


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate key in incident or coverage data")
        result[key] = value
    return result


def read_coverage(path):
    with open(path, encoding="utf-8") as fp:
        data = json.load(fp, object_pairs_hook=_unique_keys)
    records = data.get("incidents")
    if data.get("version") != 2 or not isinstance(records, dict) or not records:
        raise ValueError("Regenerate coverage by incident ID before evaluation")
    for record in records.values():
        if not isinstance(record, dict) or not isinstance(record.get("score"), dict) or not all(
            isinstance(record.get(k), list)
            for k in ("files", "files_all", "found_lines", "found_lines_2")
        ):
            raise ValueError("Incomplete coverage record")
    return records


def load_incidents(incidents_json, OUT, ignore_cov_file=False):
    with open(incidents_json, encoding="utf-8") as fp:
        incidents = json.load(fp, object_pairs_hook=_unique_keys)
    records = {}
    if not ignore_cov_file:
        path = os.path.join(OUT, COVERAGE_FILE)
        if not os.path.isfile(path):
            raise ValueError("Missing coverage_by_incident.json. Regenerate coverage from the incident manifest. Timestamp-based coverage is unsafe.")
        records = read_coverage(path)
        if records.keys() != incidents.keys():
            raise ValueError("Coverage IDs differ from incident manifest")
    for key, entry in incidents.items():
        incident = Incident(entry)
        incident.incident_id = key
        if not incident.raw_target or not incident.raw_target.strip():
            raise ValueError("Missing expert RCA in incident manifest")
        if records and not records[key]["found_lines_2"]:
            raise ValueError("Missing grounded reference for evaluation")
        incident.set_relevant_chunks(records.get(key))
        yield incident


def extract_from_sheet(row, information):

    ix = 0

    sheet = row[SHEET_KEY]

    header_to_find = SHEET_MAP[sheet][information]

    found=False

    for h in row[HEADER_KEY]:

        if h is not None and h.strip() == header_to_find:

            found=True

            break

        ix += 1

    if not found:

        print("SHOULD FIND", ">"+header_to_find+"<")

    matched_val = row[ROW_VALS_KEY][ix]

    return matched_val



def load_target_chunk_info(target_files, _target_chunks):

    for file in target_files:

        with open(file, mode="r", encoding="utf-8") as fp:

            content = json.load(fp)

            src = {"source_path":content["source"], "chunk_id":content.get("chunk_id", None)}

            _target_chunks.append(src)



def rec_to_txt(l):

    ts = l[0]

    content = l[-1]

    if ts:

        if len(l) == 2:

            if type(ts) == list:

                print(str(l))

                return None

            line = str(ts if type(ts) == str else ts.isoformat())+" "+str(content)

        else:

            line = str(l[2])+" times between "+(l[0] if type(l[0]) == str else l[0].isoformat())+" and "+(l[1] if type(l[1]) == str else l[1].isoformat())+" "+l[-1]

    else:

        line = str(content)

    return line





class Incident:

    def __init__(self, incident):

        self.chunk_folder = incident[DEST_KEY]

        self.ts = incident[TS_KEY]

        match = incident[MATCHES_KEY][0]

        row = match[ROW_KEY]

        self.description = extract_from_sheet(row, DESCRIPTION)

        self.raw_target = extract_from_sheet(row, TARGET)

        self._target=None

        self.issue_type = extract_from_sheet(row, ISSUE)

        self._target_chunks_unique = None

        self._target_chunks_all = None

        self._target_score = None
        
        self.target_times = []# not used yet

        self.line2_exact=None
        self.line_contained=None


    

    def __str__(self):

        return str(self.chunk_folder) + "\t" + str(self.ts)

    

    def get_target(self):

        if not self._target:

            converted_target = ExtractorLog.all_from_text(self.raw_target)

            preprocessed = []

            for line in converted_target:

                self.target_times.append(line[0])

                preprocessed.append(line[-1])

            self._target = ""

            for i in range(len(preprocessed)-1):

                self._target+=preprocessed[i]+"\n"

            self._target += preprocessed[-1]

        return self._target

    

    def swap_into_db(self):

        db_loader.api(root=self.chunk_folder)



    def set_relevant_chunks(self, rel_chunks):

        if rel_chunks is None:

            return

        target_files_unique = rel_chunks["files"]

        self._target_chunks_unique = []

        self._target_score = rel_chunks["score"]

        load_target_chunk_info(target_files_unique, self._target_chunks_unique)

        

        target_files_all = rel_chunks["files_all"]

        self._target_chunks_all = []

        load_target_chunk_info(target_files_all, self._target_chunks_all)
        self.line_contained = rel_chunks["found_lines"]
        self.line2_exact = rel_chunks["found_lines_2"]

    

    def get_relevant_chunks(self):

        return self._target_chunks_unique, self._target_chunks_all

    

    def get_potential_scores(self):

        return self._target_score

        



def log_file_reader(pth):

    content = None

    with open(pth, "r", encoding="utf-8") as fp:

        file = json.load(fp)

        content = file["content"]

    #if len(content) >= 1 and ((len(content[0]) == 2 and type(content[0][1])==dict) or (type(content[0][0])==dict)):

    #    print("\ndict:",pth)

    for line in line_in_content(content, pth):

        yield line



def line_in_content(content, pth=None):

    for log_entry in content:

        if len(log_entry) >= 2:

            cont = ""

            if type(log_entry[-1]) == dict:

                for k in log_entry[-1]:

                    cont += str(log_entry[-1][k])+" "

            elif type(log_entry[-1]) == str:

                cont = log_entry[-1]

            else:

                raise Exception(str(type(log_entry[1]))+" type in log_entry[1] for: "+pth)

        for line in cont.split("\n"):

            yield line