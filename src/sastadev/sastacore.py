import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from lxml import etree

from sastadev.comm_ncomm import get_noncomm_word_count, get_tb_noncomm_word_count
from sastadev.allresults import (AllResults, ExactResultsDict, getexactbyutt, MatchesDict,
                                 ResultsKey, mkresultskey)
from sastadev.ASTApostfunctions import getastamaxsamplesizeuttidsandcutoff
from sastadev.comm_ncomm import get_tb_comm_word_count, get_tb_noncomm_word_count
from sastadev.conf import settings
from sastadev.constants import correctedsuffix, false_start_mode, outtreebanksfolder, safsuffix, \
    self_correction_mode, repetition_mode
from sastadev.external_functions import str2functionmap
from sastadev.grammarerrors import find_grammar_errors_in_allresults
from sastadev.interruptedutterances import getcombinationtree, adaptresults
from sastadev.macros import expandmacros
from sastadev.methods import Method, astamethods, stapmethods, tarspmethods
from sastadev.mismatches import getmarkposition
from sastadev.query import (Query, form_process, is_core, is_literal, is_pre,
                            post_process, query_exists)
from sastadev.queryfunctions import get_tb_retracing_word_counts
from sastadev.reduceresults import exact2results, reduceallresults
from sastadev.sas_impact import maxutt
from sastadev.sas_queries import synxsid, hasxsid
from sastadev.sample_sas import sample_sas
from sastadev.sasta_explanation import finalexplanation_adapttreebank
from sastadev.sastatypes import (FileName, MethodName, Position, QId,
                                 QueryDict, SampleSizeTuple, SynTree, TreeBank,
                                 UttId)
from sastadev.stringfunctions import getallrealwords
from sastadev.targets import get_mustbedone
from sastadev.treebankfunctions import (find1, getattval, getnodeendmap,
                                        getxmetatreepositions, getxsid,
                                        getyield, is_continuation_tree, is_interrupted_tree, showtree, topcat)

singlewordWquery = """//node[@pt="ww"]/ancestor::node[@cat="top" and count(.//node[@pt!="let" and @pt!="tsw"]) = 1 ] """


@dataclass
class SastaCoreParameters:
    annotationinput: bool = False
    corr: str = 'corrn'
    themethod: Method = None
    includeimplies: bool = False
    infilename: FileName = None
    targets: int = None


def get_corrected_treebank(infullname: str) -> TreeBank:
    """
    function to obtain the corrected treebank. needed when an improved annotation form has been uploaded to compute
    communicative v. nincommunicative words etc and other fluency measures

    It is assumed that the infullname has the following form:

    {inpath}/{samplename}_SAF**.xlsx
    where ** is an arbitrary string

    the name of the file containing the corrected treebank is then

    {samplename}{correctedtreebanksuffix}.xml}

    The path where it can be found depends on the application. In sastadev it is determined by the SASTADATA datastrucure
    """
    inpath, infilename = os.path.split(infullname)
    to_position = infilename.find(safsuffix)
    if to_position != -1:
        samplename = infilename[:to_position]
        treebank_filename = f'{samplename}{correctedsuffix}.xml'
    else:
        return None
    # remove the last folder from inpath and add outtreebanksfolder
    base_inpath, last_folder = os.path.split(inpath)
    treebank_inpath = os.path.join(base_inpath, outtreebanksfolder)

    treebank_fullname  = os.path.join(treebank_inpath, treebank_filename)
    fulltreebank = etree.parse(treebank_fullname)
    if fulltreebank is None:
        return None
    treebank = fulltreebank.getroot()
    return treebank




def doauchann(intreebank: SynTree) -> SynTree:

    # deal with final explanations
    fexplanations = True
    if fexplanations:
        outtreebank = finalexplanation_adapttreebank(intreebank)
    else:
        outtreebank = intreebank

    # for tree in treebank1:
    #     showtree(tree, 'na fexplanations')

    # deal with %xlit, %xint
    # @@ to be implemented @@

    return outtreebank

target_speaker_xpath = """.//alpino_ds[descendant::meta[@name="role" and @value="Target_Child"] or
                                       descendant::meta[@name="speaker" and @value="CHI"] or
                                       descendant::meta[@name="speaker" and @value="PMA"]
                                      ]"""

target_speaker_meta_names = ['childage', 'education',  'group', 'name', 'SES','sex']
def get_speaker_meta(tb: TreeBank) -> str:
    """
    It is presupposed that a treebank contains utterances and age of only a single target speaker

    """
    #first find a tree from a target speaker
    speaker_metadata = {}
    target_speaker_tree = find1(tb, target_speaker_xpath)
    for meta in target_speaker_meta_names:
        raw_val = find1(target_speaker_tree, f'.//meta[@name="{meta}"]/@value')
        if raw_val is None:
            speaker_metadata[meta]  = ''
        else:
            speaker_metadata[meta] = str(raw_val)
    return speaker_metadata


def sastacore(origtreebank: Optional[TreeBank], correctedtreebank: TreeBank,
              annotatedfileresults: Optional[AllResults],
              scp: SastaCoreParameters) -> Tuple[AllResults, SampleSizeTuple]:
    invalidqueries = {}

    annotationinput = scp.annotationinput
    if annotationinput:
        if not (origtreebank is None and annotatedfileresults is not None):
            pass  # report an error and exit
    else:
        if not (origtreebank is not None and annotatedfileresults is None):
            pass  # report an error and exit

    # gather the treebank wide metadata that are relevant
    target_speaker_metadata = get_speaker_meta(correctedtreebank) if correctedtreebank is not None else {}

    corr = scp.corr
    themethod = scp.themethod
    methodname = themethod.name
    altcodes = themethod.altcodes
    includeimplies = False
    infilename = scp.infilename
    nodeendmap = {}
    targets = scp.targets

    rawexactresults: ExactResultsDict = {}
    allmatches: MatchesDict = {}

    # @vanaf nu gaat het om een treebank, dus hier een if statement toevoegen-done
    if annotationinput:
        allutts = annotatedfileresults.allutts
        uttcount = len(allutts)
        exactresults = annotatedfileresults.exactresults
        analysedtrees = annotatedfileresults.analysedtrees
        uttcount = annotatedfileresults.uttcount
        coreresults = annotatedfileresults.coreresults
        postresults = annotatedfileresults.postresults
        allmatches = annotatedfileresults.allmatches
        infilename = annotatedfileresults.filename
    else:
        if origtreebank.tag != 'treebank':
            settings.LOGGER.error(
                "Input treebank file does not contain a treebank element")
            exit(-1)
        allutts = {}
        uttcount = 0
        # if includeimplies:   # not needed anymore, now part of the Tarsp Index
        #    themethod.queries['T120'].query = singlewordWquery

        # analysedtrees consists of (uttid, syntree) pairs in the order in which they come in
        analysedtrees: List[(UttId, SynTree)] = []
        interrupted_tree = None
        continuation_tree = None
        for syntree in correctedtreebank:
            uttcount += 1

            mustbedone = get_mustbedone(syntree, targets, scp.themethod)
            if mustbedone:
                # uttid = getuttid(syntree)
                # analysedtrees consists of (uttid, syntree) pairs in order
                uttid = getxsid(syntree)
                verbose = False
                if verbose:
                    print(uttid)
                analysedtrees.append((uttid, syntree))
                if is_interrupted_tree(syntree):
                    interrupted_tree = syntree
                if is_continuation_tree(syntree) and interrupted_tree is not None:
                    continuation_tree = syntree
                    # continuation_tree != interrupted_tree is needed if the codes occur in the same utterance,
                    # e.g in Auristrain TD26, 7: <bij de keuken> [/] bij de keuken is ə (ka)pot +-, +, (ge)maakt. [+ G]
                    if continuation_tree != interrupted_tree:
                        syntree = getcombinationtree(interrupted_tree, continuation_tree)

                doprequeries(syntree, themethod.queries,
                             rawexactresults, allmatches, invalidqueries)
                docorequeries(syntree, themethod.queries,
                              rawexactresults, allmatches, invalidqueries)

                # continuation_tree != interrupted_tree is needed if the codes occur in the same utterance,
                # e.g in Auristrain TD26, 7: <bij de keuken> [/] bij de keuken is ə (ka)pot +-, +, (ge)maakt. [+ G]
                if (continuation_tree is not None  and interrupted_tree is not None and
                        continuation_tree != interrupted_tree):
                    rawexactresults = adaptresults(rawexactresults, syntree, interrupted_tree)
                    interrupted_tree = None
                    continuation_tree = None

                # showtree(syntree)
                if uttid in nodeendmap:
                    settings.LOGGER.error(
                        'Duplicate uttid in sample: {}'.format(uttid))
                nodeendmap[uttid] = getnodeendmap(syntree)

                # uttno = getuttno(syntree)
                # allutts[uttno] = getyield(syntree)
                allutts[uttid] = getyield(syntree)


        # determine exactresults and apply the filter to catch interdependencies between prequeries and corequeries
        # rawexactresults = getexactresults(allmatches)
        rawexactresults2 = passfilter(rawexactresults, themethod)
        exactresults = rawexactresults2

        # pas hier de allutts en de rawexactresults2 aan om expansies te ontdoen, gebseerd op de nodeendmap
        # @@to be implemented @@ of misschien in de loop hierboven al?

    # @ en vanaf hier kan het weer gemeenschappelijk worden; er met dus ook voor de annotatiefile een exactresults opgeleverd worden
    # @d epostfunctions for lemma's etc. moeten mogelijk wel aangepast worden

    if includeimplies:
        pass
        # allmatches, rawexactresults = removeimplies(allmatches, exactresults, themethod)
    else:
        rawexactresults = exactresults

    # adapt the exactresults  positions to the reference
    if annotationinput:
        exactresults = rawexactresults
    else:
        exactresults = adaptpositions(rawexactresults, nodeendmap)

    coreresults = exact2results(exactresults)


    postresults: Dict[ResultsKey, Any] = {}
    allresults = AllResults(uttcount, coreresults, exactresults, postresults, allmatches, infilename,
                            analysedtrees,
                            allutts, annotationinput, speaker_metadata=target_speaker_metadata)

    if correctedtreebank is not None:
        commwordcounts: List[Tuple[UttId, int]] = get_tb_comm_word_count(correctedtreebank)
        noncommwordcounts: List[Tuple[UttId, int]] = get_tb_noncomm_word_count(correctedtreebank)

        false_start_word_counts = get_tb_retracing_word_counts(correctedtreebank, mode= false_start_mode)
        self_correction_word_counts = get_tb_retracing_word_counts(correctedtreebank, mode=self_correction_mode)
        repetition_word_counts = get_tb_retracing_word_counts(correctedtreebank, mode=repetition_mode)
    else:
        settings.LOGGER.error('No corrected treebank found')
        commwordcounts: List[Tuple[UttId, int]] = []
        noncommwordcounts: List[Tuple[UttId, int]] = []
        false_start_word_counts = []
        self_correction_word_counts = []
        repetition_word_counts = []

    allresults.commwordcounts = commwordcounts
    allresults.noncommwordcounts = noncommwordcounts
    allresults.false_start_word_counts = false_start_word_counts
    allresults.self_correction_word_counts = self_correction_word_counts
    allresults.repetition_word_counts = repetition_word_counts

    samplesizefunction = getsamplesizefunction(methodname)
    samplesizetuple: SampleSizeTuple = samplesizefunction(allresults)

    postquerylist: List[QId] = [
        q for q in themethod.postquerylist if themethod.queries[q].process == post_process]
    formquerylist: List[QId] = [
        q for q in themethod.postquerylist if themethod.queries[q].process == form_process]

    # we assume the reduction must be done before the postqueries
    allresults = reduceallresults(allresults, samplesizetuple, methodname)



    dopostqueries(allresults, postquerylist, themethod.queries)



    dopostqueries(allresults, formquerylist, themethod.queries)

    allresults = find_grammar_errors_in_allresults(allresults)


    xmlfilename = ''
    datasetname = ''
    select_criterion = hasxsid
    exactresultsbyuttid = getexactbyutt(allresults.exactresults)
    if correctedtreebank is not None:
        allresults.fullsasresults = sample_sas(correctedtreebank,exactresultsbyuttid, select_criterion,
                             datasetname, xmlfilename, themethod)
    else:
        allresults.fullsasresults = []
    allresults.sasresults = allresults.fullsasresults[:maxutt]

    return allresults, samplesizetuple


def getexactposition(m: SynTree) -> int:
    mcat = getattval(m, 'cat')
    if mcat == topcat:
        result = 0
    else:
        result = int(getattval(m, 'begin')) + 1
    return result


def doqueries(syntree: SynTree, queries: QueryDict, exactresults: ExactResultsDict, allmatches: MatchesDict,
              criterion: Callable[[Query], bool], invalidqueries):
    # global invalidqueries
    uttid = getxsid(syntree)
    # uttid = getuttidorno(syntree)
    omittedwordpositions = getxmetatreepositions(
        syntree, 'Omitted Word', poslistname='annotatedposlist')
    # print(uttid)
    # core queries
    for queryid in queries:  # @@ dit aanpassen voor literals en voor Resultskey; check read_referencefile
        # if queryid not in exactresults: # not needed becaysetaken care of below
        #     exactresults[queryid] = []
        thequeryobj = queries[queryid]
        if criterion(thequeryobj):
            if query_exists(thequeryobj):
                thelistedquery = thequeryobj.query
                if isxpathquery(thelistedquery):
                    expandedquery = expandmacros(thelistedquery)
                    thequery = "." + expandedquery
                    try:
                        matches = syntree.xpath(thequery)
                    except etree.XPathEvalError as e:
                        invalidqueries[queryid] = e
                        matches = []
                else:
                    thef = str2functionmap[thelistedquery]
                    matches = thef(syntree)
            else:
                matches = []
                exactresults[mkresultskey(queryid)] = []
            # matchingids = [uttid for x in matches]
            for m in matches:
                # showtree(m)
                reskey = getreskey(queryid, m, queries)
                if m is None:
                    showtree(syntree, text='in doqueries: Nonematch')
                if (reskey, uttid) in allmatches:
                    allmatches[(reskey, uttid)].append((m, syntree))
                else:
                    allmatches[(reskey, uttid)] = [(m, syntree)]
                exactresult = (uttid, getexactposition(m))
                if reskey in exactresults:
                    exactresults[reskey].append(exactresult)
                else:
                    exactresults[reskey] = [exactresult]
            # if queryid in results:
            #    results[queryid].update(matchingids)
            # else:
            #    results[queryid] = Counter(matchingids)


def docorequeries(syntree: SynTree, queries: QueryDict, results: ExactResultsDict, allmatches: MatchesDict, invalidqueries):
    doqueries(syntree, queries, results, allmatches, is_core, invalidqueries)


def doprequeries(syntree: SynTree, queries: QueryDict, results: ExactResultsDict, allmatches: MatchesDict, invalidqueries):
    doqueries(syntree, queries, results, allmatches, is_pre, invalidqueries)


def dopostqueries(allresults: AllResults, postquerylist: List[QId], queries: QueryDict):
    # post queries
    for queryid in postquerylist:
        thequeryobj = queries[queryid]
        if query_exists(thequeryobj):
            thelistedquery = thequeryobj.query

            # it is assumed that these are all python functions
            thef = str2functionmap[thelistedquery]
            result = thef(allresults, queries)
            allresults.postresults[queryid] = result


def passfilter(rawexactresults: ExactResultsDict, method: Method) -> ExactResultsDict:
    """
    let only those through that satisfy the filter
    :param rawexactresults: dictionary with ResultsKey as key and a Counter as value, exact results
    :param method: Method object
    :return: a filtered version of rawexactresults: results that pass the filter
    """
    #    exactresults: ExactResultsDict = defaultdict(list)  # hiermee ontstaat een probleem: dictionary size changed in iteration
    exactresults: ExactResultsDict = {}
    queries = method.queries
    for reskey in rawexactresults:
        queryid = reskey[0]
        query = queries[queryid]
        queryfilter = query.filter
        thefilter = method.defaultfilter if queryfilter is None or queryfilter == '' else str2functionmap[
            queryfilter]
        exactresults[reskey] = [r for r in rawexactresults[reskey]
                                if reskey in rawexactresults and thefilter(query, rawexactresults, r)]
    return exactresults


def adaptpositions(rawexactresults: ExactResultsDict, nodeendmap) -> ExactResultsDict:
    newexactresults: ExactResultsDict = {}
    for qid in rawexactresults:
        newlist = []
        for (uttid, position) in rawexactresults[qid]:
            newposition = getmarkposition(position, nodeendmap, uttid)
            newtuple = (uttid, newposition)
            newlist.append(newtuple)
        newexactresults[qid] = newlist
    return newexactresults


def isxpathquery(query: str) -> bool:
    cleanquery = query.lstrip()
    return cleanquery.startswith('//')


def getreskey(qid: QId, m: SynTree, queries: QueryDict) -> ResultsKey:
    if m is None:
        return mkresultskey(qid)
    thequery = queries[qid]
    if is_literal(thequery):
        litfunc = str2functionmap[thequery.literal]
        thevalue = litfunc(m)
        return mkresultskey(qid, thevalue)
    else:
        return mkresultskey(qid)


def getsamplesizefunction(methodname: MethodName) -> Callable:
    if methodname in astamethods:
        result = getastamaxsamplesizeuttidsandcutoff
    elif methodname in tarspmethods:
        # @@to be implemented
        result = getmaxsamplesizeuttidsandcutoff
    elif methodname in stapmethods:
        # @@to be implemented
        result = getmaxsamplesizeuttidsandcutoff
    return result


def getmaxsamplesizeuttidsandcutoff(allresults: AllResults) -> Tuple[List[UttId], int, Position]:
    cutoffpoint = None
    words = getallrealwords(allresults)
    cumwordcount = 0
    wordcounts: Dict[UttId, Tuple[int, int, int]] = {}
    uttidlist = []
    for uttid in allresults.allutts:
        basewordcount = sum(words[uttid].values())
        ignorewordcount = 0  # getignorewordcount(allresults, uttid)
        wordcount = basewordcount - ignorewordcount
        wordcounts[uttid] = (basewordcount, ignorewordcount, wordcount)
        uttidlist.append(uttid)
        cumwordcount += wordcount
    result = (uttidlist, cumwordcount, cutoffpoint)
    return result
