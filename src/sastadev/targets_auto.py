"""
module to support automatic selection of utterances

in principle each utterance uttered by the targe speaker is considered
* for tarsp
  * if there is +G marking, then all +G marked utterances are selected, plus other non-VU utterances to get to the required number (>=40)
  * if an utterance has a syn or xsyn tier, it is included
  * +VU marked utterances are considered VU and counted as such
* for stap
  * if  there is +VU marking, all VU-marked utterances are selected, plus other selectable utterances to get to the required number (>=50)
* for asta
  * every utterance by the target speaker is considered
* for all:
  * if there are explicitly numbered utterances, the number utterances are included
"""
from dataclasses import dataclass
from lxml import etree
import os
from sastadev.CHAT_Annotation import CHAT_trailing_off
from sastadev.conf import settings
from sastadev.constants import outtreebanksfolder
from sastadev.datasets import dsname2method, alldatasets
from sastadev.implied_by import get_method_by_name
from sastadev.macros import expandmacros
from sastadev.methods import getmethodfromfile, Method, tarsp, stap, asta
from sastadev.queryfunctions import vudivers
from sastadev.sastatypes import SynTree, HeadedTable, TreeBank
from sastadev.stringfunctions import chatxxxcodes
from sastadev.treebankfunctions import find1, getattval as gav, getnodeyield, getuttno, getsentence
from sastadev.xlsx import mkworkbook
from typing import List, Tuple

# this must move to the methods module
tarsp_min_utt_count = 40
stap_min_utt_count = 50

xsidxpath = './/alpino_ds[.//meta[@name="xsid"]]'
intargetvalxpath = './/meta[@name="intarget"]/@value'
xsidvalxpath = './/meta[@name="xsid"]/@value'
synxpath = './/alpino_ds[.//meta[@name="syn"]]'
xsynxpath = './/alpino_ds[.//meta[@name="xsyn"]]'
post_g_xpath = '''.//alpino_ds[.//xmeta[@name="Postcode" and @value="['G']"]]'''
post_vu_xpath = '''.//alpino_ds[.//xmeta[@name="Postcode" and @value="['VU']"]]'''

target_speaker_xpath = """.//alpino_ds[descendant::meta[@name="role" and @value="Target_Child"] or
                                       descendant::meta[@name="speaker" and @value="CHI"] or
                                       descendant::meta[@name="speaker" and @value="PMA"]
                                      ]"""
all_utts_xpath  ='.//alpino_ds'
postcode_values_xpath = """.//xmeta[@name="Postcode"]/@value"""
vu_xpath = expandmacros(""".//node[%vu_soc_aangp% or %vu_nee_ja%]""")


@dataclass
class TargetData():
    xsids: List[SynTree]
    syns: List[SynTree]
    xsyns: List[SynTree]
    post_g_s: List[SynTree]
    post_vu_s: List[SynTree]
    target_speaker_utts: List[SynTree]
    all_utts: List[SynTree]

    def torow(self):
        result = [len(self.xsids), len(self.syns), len(self.xsyns), len(self.post_g_s), len(self.post_vu_s),
                  len(self.target_speaker_utts), len(self.all_utts)]
        return result

    def getheader(self):
        header = ['xsids', 'syns', 'xsyns', 'post_g_s', 'post_vu_s', 'target_speaker_utts', 'all_utts']
        return header


def get_target_data(treebank: TreeBank, method: Method):
    xsids = treebank.xpath(xsidxpath)
    syns = treebank.xpath(synxpath)
    xsyns = treebank.xpath(xsynxpath)
    post_g_s = treebank.xpath(post_g_xpath)
    post_g_s_xsids = [find1(tree, './/meta[@name="xsid"]/@value') for tree in post_g_s]
    post_vu_s = treebank.xpath(post_vu_xpath)
    target_speaker_utts = treebank.xpath(target_speaker_xpath)
    all_utts = treebank.xpath(all_utts_xpath)
    junk = 0

    target_data = TargetData(xsids=xsids, syns=syns, xsyns=xsyns, post_g_s=post_g_s,
                             post_vu_s=post_vu_s, target_speaker_utts=target_speaker_utts,
                             all_utts=all_utts)

    return target_data

def get_postcode_values(tree: SynTree) -> List[str]:
    raw_results = tree.xpath(postcode_values_xpath)
    results = [clean_postcode_value(val) for val in raw_results]
    return results

def clean_postcode_value(postcode_value: str) -> str:
    try:
        cleanpostcodes = eval(postcode_value)
    except SyntaxError as e:
        cleanpostcodes = []
        settings.LOGGER.error(f'Syntax error in postcode: {postcode_value}. Value ignored')
    result = cleanpostcodes[0] if len(cleanpostcodes) > 0 else 'none'
    return result

# other postcodes: A (afvaller), NA (niet analyseren), OU (onverstaanbare uiting), OD (onverstaanbare delen), H (tbd), HW (herhaalde woorden)
# more postcodes exc (exclude), EA (elliptic answer), jar (jargon)
toskip_postcodes = ['A', 'EA', 'exc', 'H', 'HW', 'jar', 'NA', 'OU' ]

todo, todo_g, todo_vu, todo_xsid, todo_syn, todo_xsyn, vu, skip, extra, unfinished, ou = 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
def get_status(tree: SynTree, target_data: TargetData, method: Method, extracount:int=0) -> Tuple[int, str, int]:
    new_extracount = extracount
    postcode_values = get_postcode_values(tree)
    postcode_value = postcode_values[0] if len(postcode_values) > 0 else 'none'
    if method.name == tarsp:
        shortage = len(target_data.post_g_s) < tarsp_min_utt_count
    elif method.name == stap:
        shortage = len(target_data.post_vu_s) < stap_min_utt_count
    if method.name == tarsp and 'G' in postcode_values:
        result = todo_g
    elif method.name == stap and 'VU' in postcode_values:
        result = todo_vu
    elif postcode_value in toskip_postcodes:
        result = skip
    elif tree in target_data.xsids:
        result = todo_xsid
    elif tree in target_data.post_vu_s:
        result = vu
    elif tree in target_data.syns:
        result = todo_syn
        new_extracount += 1
    elif tree in target_data.xsyns:
        result = todo_xsyn
        new_extracount += 1
    elif  new_extracount < shortage and tree in target_data.target_speaker_utts:
        result = extra
        new_extracount += 1
    elif tree in target_data.target_speaker_utts and method.name in [tarsp, stap] and shortage  > new_extracount :
        # additional method-specific conditions
        if method.name == tarsp:
            result = select_tarsp_utt(tree, target_data)
        elif method.name == stap:
            result = select_stap_utt(tree, target_data)
        result = extra
        new_extracount += 1
    elif tree in target_data.target_speaker_utts and method.name == asta:
        result = select_asta_utt(tree, target_data)
    else:
        uttno = getuttno(tree)
        sentence = getsentence(tree)
        settings.LOGGER.warning(f'Unknown utterance configuration for utterance {uttno}: {sentence} ')
        result = todo
    return result, postcode_value, new_extracount


def select_utt(tree: SynTree, target_data: TargetData, method: Method) -> int:
    if method.name == tarsp:
        result = select_tarsp_utt(tree, target_data)
    elif method.name == stap:
        result = select_stap_utt(tree, target_data)
    elif method.name == asta:
        result = select_asta_utt(tree, target_data)
    return result



def select_tarsp_utt(tree: SynTree, target_data: TargetData) -> int:
    # afvallers p. 31
    # onverstaanbaar p. 32: must be done by the annotator @ except when the utterance is just xxx/yyy/www
    if is_single_unintelligible_word(tree):
        result = ou
    # afwijkend p. 32: must be done by the annotator
    # niet af p. 32
    elif is_unfinished(tree):
        result = unfinished
    # twijfel: p. 32: must be done by the annotator

    # Reacties/S verdeling hoort ergens anders

    # vaste uitdrukkingen
    # @sterotiepe uitdrukkingen still to be implemented
    elif is_vu_utt(tree):
        result = vu
    else:
        result = todo
    return result



def select_stap_utt(tree: SynTree, target_data: TargetData) -> int:
    result = extra
    return result

def select_asta_utt(tree: SynTree, target_data: TargetData) -> int:
    result = todo
    return result


def is_unfinished(tree: SynTree) -> bool:
    trailing_off = tree.xpath(f""".//xmeta[@name={CHAT_trailing_off}""")
    result = trailing_off != []
    return result

def is_vu_utt(tree: SynTree) -> bool:
    # @sterotiepe uitdrukkingen still to be implemented  
    vu_word_nodes1 = tree.xpath(vu_xpath)
    nodeyield = getnodeyield(tree)
    divers_nodes = vudivers(tree)
    vu_word_nodes = vu_word_nodes1 + divers_nodes
    result = all([node in vu_word_nodes or gav(node, 'pt') == 'let' for node in nodeyield])
    return result

def is_single_unintelligible_word(tree: SynTree) -> bool:
    nodeyield = getnodeyield(tree)
    result = all([gav(node, 'word') in chatxxxcodes or gav(node, 'pt') == 'let' for node in nodeyield])
    return result


def summary2table(datasummary: dict) -> HeadedTable:
    table  = []
    header = []
    for (dataset_name, sample_name) in datasummary:
        target_data = datasummary[(dataset_name, sample_name)]
        row = target_data.torow()
        full_row = [dataset_name, sample_name] + row
        table.append(full_row)
        if header == []:
            header = target_data.getheader()
            fullheader = ['dataset','sample'] + header

    return fullheader, table

def try_select():
    datasummary = {}
    for dataset in alldatasets:
        dataset_name = dataset.name
        # dataset_name = 'auristest'
        method_name = dsname2method[dataset_name]
        method = get_method_by_name(method_name)
        inpath = os.path.join(settings.DATAROOT, dataset_name, outtreebanksfolder)
        if os.path.exists(inpath):
            raw_treebank_names = os.listdir(inpath)
            treebank_names = [fn for fn in raw_treebank_names if fn.endswith('.xml')]
            for treebank_name in treebank_names:
                treebank_fullname = os.path.join(inpath, treebank_name)
                fulltreebank = etree.parse(treebank_fullname)
                treebank = fulltreebank.getroot()
                target_data = get_target_data(treebank, method)
                datasummary[(dataset_name, treebank_name)] = target_data
                junk = 0
        else:
            print(f'Warning: No folder found for: {dataset_name}: {inpath}')

    header, table = summary2table(datasummary)
    outfilename = 'utt_selection_stats.xlsx'
    outpath = os.path.join(settings.SD_DIR, 'data', 'utt_selection')
    if not os.path.exists(outpath):
        os.makedirs(outpath)
    outfullname = os.path.join(outpath, outfilename)
    wb = mkworkbook(outfullname, [header], table, freeze_panes=(1,0))
    wb.close()

if __name__ == '__main__':
    try_select()