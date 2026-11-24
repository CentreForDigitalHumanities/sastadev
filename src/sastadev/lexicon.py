'''
The lexicon module is the interface to the lexicon.
It is intended to abstract from the concrete lexicon used.

Currently we especially use the CELEX lexicon.
This module also contains some special word lists. Perhaps we should set up a special Exception List module
for this purpose.


'''
import json
import os
from collections import defaultdict
from typing import Any, Dict, List, Optional

from sastadev import celexlexicon, treebankfunctions
from sastadev.conf import settings
from sastadev.methods import MethodName, stap, tarsp
from sastadev.namepartlexicon import (namepart_isa_namepart,
                                      namepart_isa_namepart_uc)
from sastadev.readcsv import readcsv
from sastadev.sastatypes import CELEX_INFL, DCOITuple, Lemma, SynTree, WordInfo
from sastadev.stringfunctions import ispunctuation, strip_accents
from sastadev.tblex import isalpinonouncompound

alpinoparse = settings.PARSE_FUNC
space = ' '

celex = 'celex'
alpino = 'alpino'

# the CHAT codes xxx and yyy must be recognised as valid codes and as valid words in some cases
chatspecials = ['xxx', 'yyy']


lexicon = celex

spelling_min_frq = 50   # this is the frequency assigned to words that did not occur

#Alpino often analyses certain words as tsw though they should be analysed as nouns
tswnouns = ['baby', 'jongen', 'juf', 'juffrouw', 'mam', 'mama', 'mamma', 'meisje', 'mens', 'meneer', 'mevrouw',
            'pap', 'papa', 'pappa', 'stouterd', 'opa', 'oma']

de = '1'
het = '2'
# List of de-determiners, List of corresponding het-determiners, and implicitly by this a mapping between the two
dets = {}
dets[de] = ['de', 'die', 'deze', 'onze', 'welke', 'iedere', 'elke', 'zulke']
dets[het] = ['het', 'dat', 'dit', 'ons', 'welk', 'ieder', 'elk', 'zulk']

possessive_determiners = ['mijn' , "m'n", "jouw", "je", "uw", "zijn", "z'n", "haar", "d'r",
                          "ons", "onze", "jullie", "hun"]
definite_determiners = ['de', 'het', 'deze', 'die', 'dit', 'dat']

valid_ambiguous_words = ['zijn', 'wel', 'niet', 'effe', 'mij', 'drinken', 'dees', 'hun', 'vin', 'pot', 'jou', 'ken']

rpronoun_lemmas = ['daar', 'er', 'ergens', 'hier', 'nergens', 'overal', 'waar']

alt_pt_ww_n_pairdict = {'eten': 'voedsel', 'drinken': 'voedsel'}

hwwilemmas = {'behoren', 'blijven', 'doen', 'gaan', 'hoeven', 'horen', 'komen', 'kunnen',
              'laten', 'liggen','lopen', 'mogen', 'moeten',
              'staan', 'willen', 'zijn', 'zitten', 'zullen'}

question_promotors = {'nou', 'nu', 'toch', 'dan'}

adj_e_exceptions = [('onder', 'andere')]

type_I_adj_n_pairs = [('Nederlands', 'elftal'), ('academisch', 'ziekenhuis')]

def initializelexicon(lexiconfilename) -> set:
    lexicon = set()
    fptuples = readcsv(lexiconfilename, header=False)
    for _, fp in fptuples:
        strippedwords = [el.strip() for el in fp]
        if len(strippedwords) == 1:
            lexicon.add(strippedwords[0])
        else:
            lexitem = tuple(strippedwords)
            lexicon.add(lexitem)
    return lexicon

def initializelexicondict(lexiconfilename) -> Dict[str,str]:
    lexicon = {}
    fptuples = readcsv(lexiconfilename, header=False)
    for _, fp in fptuples:
        strippedword = fp[0].strip()
        strippedreplacement = fp[1].strip()
        lexicon[strippedword] = strippedreplacement
    return lexicon


def geninitializelexicondict(lexiconfilename, key: int, header=True) -> Dict[str, List[str]]:
    lexicon = {}
    fptuples = readcsv(lexiconfilename, header=header)
    for _, fp in fptuples:
        strippedkey = fp[key].strip()
        strippedentry = [el.strip() for el in fp]
        lexicon[strippedkey] = strippedentry
    return lexicon


def initializelexicondefdict(lexiconfilename) -> Dict[str,List[str]]:
    lexicon = defaultdict(list)
    fptuples = readcsv(lexiconfilename, header=False)
    for _, fp in fptuples:
        strippedword = fp[0].strip()
        strippedreplacement = fp[1].strip()
        lexicon[strippedword].append(strippedreplacement)
    return lexicon

def get_tuple_lexicon(lexicon_full_name) -> set:
    lexicon = set()
    i_rows = readcsv(lexicon_full_name, header=False)
    for _, row in i_rows:
        stripped_row = [el.strip() for el in row]
        stripped_tuple = tuple(stripped_row)
        lexicon.add(stripped_tuple)
    return lexicon



def isa_namepart(word: str) -> bool:
    '''
    is the word a name part
    :param word:
    :return:
    '''
    return namepart_isa_namepart(word)


def isa_namepart_uc(word: str) -> bool:
    '''
    is the word in upper case a name part
    :param word:
    :return:
    '''
    return namepart_isa_namepart_uc(word)


def lookup(dct: Dict[str, Any], key: str) -> str:
    '''
    looks up key in dct, if so it returns dct[key] else ''
    :param dct:
    :param key:
    :return:
    '''
    result = dct[key] if key in dct else ''
    return result


def pvinfl2dcoi(word: str, infl: CELEX_INFL, lemma: Lemma) -> Optional[DCOITuple]:
    '''
    encodes the CELEX code infl for word (which must be a pv) as a DCOI Tuple
    at least if the CELEX lexicon is used, else None
    :param word:
    :param infl:
    :param lemma:
    :return:
    '''
    if lexicon == celex:
        results = celexlexicon.celexpv2dcoi(word, infl, lemma)
        wvorm = lookup(results, 'wvorm')
        pvtijd = lookup(results, 'pvtijd')
        pvagr = lookup(results, 'pvagr')
        positie = lookup(results, 'positie')
        buiging = lookup(results, 'buiging')
        dcoi_infl = []
        atts = [wvorm, pvtijd, pvagr, positie, buiging]
        for att in atts:
            if att != '':
                dcoi_infl.append(att)
        result = tuple(dcoi_infl)
    else:
        result = None
    return result


def isa_vd(word) -> bool:
    return celexlexicon.isa_vd(word)

def isa_inf(word) -> bool:
    return celexlexicon.isa_inf(word)


def getwordposinfo(word: str, pos: str) -> List[WordInfo]:
    '''
    yields the list of WordInfo for word str with part of speech code pos by looking it up in the lexicon in use
    :param word:
    :param pos:
    :return:
    '''
    results = []
    if lexicon == celex:
        results = celexlexicon.getwordposinfo(word, pos)
        if results == []:
            cleanword = strip_accents(word)
            results = celexlexicon.getwordposinfo(cleanword, pos)
    return results


def getwordinfo(word: str) -> List[WordInfo]:
    '''
    yields the list of WordInfo for word str  by looking it up in the lexicon in use
    :param word:
    :return:
    '''
    results = []
    if lexicon == celex:
        results = celexlexicon.getwordinfo(word)
        if results == []:
            cleanword = strip_accents(word)
            results = celexlexicon.getwordinfo(cleanword)
    return results


def informlexicon(word: str) -> bool:
    '''
    checks whether word is in the  word form lexicon
    :param word:
    :return:
    '''
    allwords = word.split(space)
    result = True
    for aword in allwords:
        if lexicon == 'celex':
            wordfound = celexlexicon.incelexdmw(aword)
            if not wordfound:
                cleanword = strip_accents(aword)
                wordfound = celexlexicon.incelexdmw(cleanword)
            result = result and wordfound
        elif lexicon == 'alpino':
            result = False
        else:
            result = False
    return result


def informlexiconpos(word: str, pos: str) -> bool:
    '''
    checks whether word with part of speech code pos is in the word form lexicon
    :param word:
    :param pos:
    :return:
    '''

    allwords = word.split(space)
    result = True
    for aword in allwords:
        if lexicon == 'celex':
            wordfound = celexlexicon.incelexdmwpos(aword, pos)
            if not wordfound:
                cleanword = strip_accents(aword)
                wordfound = celexlexicon.incelexdmwpos(cleanword, pos)
            result = result and wordfound
        elif lexicon == 'alpino':
            result = False
        else:
            result = False
    return result

def issuperadjective(wrd: str) -> bool:
    lcwrd = wrd.lower()
    stem = lcwrd[5:]
    result = lcwrd.startswith('super') and informlexiconpos(stem, 'adj')
    return result



def chatspecial(word: str) -> bool:
    result = word in chatspecials
    return result

# moved to tblex
# def known_word(word: str, includealpinonouncompound=True) -> bool:
#     '''
#     a word is considered to be a known_word if it occurs in the word form lexicon,
#     if it is a name part, or if it is a chatspecial item, or in a lexicon with additional words,
#     or  a compound noun recognised as such by Alpino (the latter unless excluded)
#     but not in the nonwordslexicon
#     :param word:
#     :return:
#     '''
#     result = informlexicon(word)  or isa_namepart(word) or \
#              chatspecial(word) or word in additionalwordslexicon or \
#              word in spellingadditions or isallersuperlative(word) or issuperadjective(word)
#     if includealpinonouncompound:
#         result = result or isalpinonouncompound(word)
#     result = result and word not in nonwordslexicon
#     return result
#

comma = ','
compoundsep = '_'

# def validword(wrd: str, methodname: MethodName, includealpinonouncompound=True) -> bool:
#     result = wrd == '' or known_word(wrd, includealpinonouncompound=includealpinonouncompound)
#     if methodname in {tarsp, stap}:
#         result = result and not nochildword(wrd)
#     return result
#
# def validnotalpinocompoundword(wrd: str, methodname: MethodName) -> bool:
#     result = validword(wrd, methodname, includealpinonouncompound=False)
#     return result


def nochildword(wrd: str) -> bool:
    result = wrd in nochildwords
    return result

# moved to tblex.py
# def isalpinonouncompound(wrd: str) -> bool:
#     if ispunctuation(wrd):
#         return False
#     fullstr = f'geen {wrd}'  # geen makes it a noun and can combine with uter and neuter, count and mass, sg and plural
#     tree = alpinoparse(fullstr)
#     # find the noun
#     if tree is None:
#         settings.LOGGER.error(f'Parsing {fullstr} failed')
#         return False
#     nounnode = treebankfunctions.find1(tree, './/node[@pt="n"]')
#     if nounnode is None:
#         # settings.LOGGER.error(f'No noun found in {fullstr} parse')
#         return False
#     nounwrd = treebankfunctions.getattval(nounnode, 'word')
#     if nounwrd != wrd:
#         settings.LOGGER.error(f'Wrong noun ({nounwrd}) found in {fullstr} parse')
#         return False
#     nounlemma = treebankfunctions.getattval(nounnode, 'lemma')
#     if compoundsep in nounlemma:
#         parts = nounlemma.split(compoundsep)
#         unknownparts = [part for part in parts if not known_word(part) and part != "DIM"]
#         result = unknownparts == []
#         if not result:
#             settings.LOGGER.error(f'Unknown words ({comma.join(unknownparts)}) found in {fullstr} parse')
#             return False
#         return True
#     else:
#         return False

def tuple_lexicon_2_map(tuple_lexicon: set) -> dict:
    result = defaultdict(list)
    for k, v in tuple_lexicon:
        result[k].append(v)
    return result


def isallersuperlative(wrd:str) -> bool:
    result = wrd.startswith('aller') and (wrd.endswith('st') or wrd.endswith('ste')) and informlexicon(wrd[5:])
    return result

def getinflforms(thesubj: SynTree, thepv: SynTree, inversion: bool) -> List[str]:
    '''
    yields the list of  finite verb word forms that
    -agrees with the subject node (thesubj),
    -has the same lemma as the word form in the pv node
    -is compatible with whether there is inversion or not
    :param thesubj:
    :param thepv:
    :param inversion:
    :return:
    '''
    if lexicon == 'celex':
        pt = treebankfunctions.getattval(thepv, 'pt')
        pos = celexlexicon.pos2posnum[pt]
        infl = celexlexicon.dcoiphi2celexpv(thesubj, thepv, inversion)
        lemma = treebankfunctions.getattval(thepv, 'lemma')
        results = celexlexicon.getinflforms(lemma, pos, infl)
    else:
        results = []
    return results

def alldutchwords(correct: str) -> bool:
    newcorrect = correct
    words = newcorrect.split()
    result = all([isvalidtoken(word) for word in words])
    return result

# def allenglishwords(correct:str) -> bool:
#     newcorrect = correct
#     words = newcorrect.split()
#     result = all([word in englishlexicon for word in words])
#     result = result and len(words) > 1
#     return result


def isvalidtoken(wrd:str) -> bool:
    result = known_word(wrd) or ispunctuation(wrd)
    return result



lexiconfoldername = 'data/aux_lexicons'

nochildwordsfilename = 'nochildwords.txt'
nochildwordsfullname = os.path.join(settings.SD_DIR, lexiconfoldername, nochildwordsfilename)
nochildwords = initializelexicon(nochildwordsfullname)

wordsunknowntoalpinofilename = 'wordsunknowntoalpino.txt'
wordsunknowntoalpinofullname = os.path.join(settings.SD_DIR, lexiconfoldername, wordsunknowntoalpinofilename)
wordsunknowntoalpinolexicondict = initializelexicondefdict(wordsunknowntoalpinofullname)


filledpausesfilename = 'filledpauseslexicon.txt'
filledpausesfullname = os.path.join(settings.SD_DIR, lexiconfoldername, filledpausesfilename)
filledpauseslexicon = initializelexicon(filledpausesfullname)

nomlulexiconfilename = 'notanalyzewords.txt'
nomlulexiconfullname = os.path.join(settings.SD_DIR, lexiconfoldername, nomlulexiconfilename)
nomlulexicon = initializelexicon(nomlulexiconfullname)

vuwordslexiconfilename = 'vuwordslexicon.txt'
vuwordslexiconfullname = os.path.join(settings.SD_DIR, lexiconfoldername, vuwordslexiconfilename)
vuwordslexicon = initializelexicondict(vuwordslexiconfullname)

additionalwordsfilename = 'additionalwordslexicon.txt'
additionalwordsfullname = os.path.join(settings.SD_DIR, lexiconfoldername, additionalwordsfilename)
additionalwordslexicon = initializelexicon(additionalwordsfullname)

nonwordsfilename = 'nonwordslexicon.txt'
nonwordsfullname = os.path.join(settings.SD_DIR, lexiconfoldername, nonwordsfilename)
nonwordslexicon = initializelexicon(nonwordsfullname)

spellingadditionsfilename  = 'spellingadditions.txt'
spellingadditionsfullname = os.path.join(settings.SD_DIR, lexiconfoldername, spellingadditionsfilename)
spellingadditions = initializelexicon(spellingadditionsfullname)

wrongposwordslexiconfilename = 'wrongposwordslexicon.txt'
wrongposwordslexiconfullname = os.path.join(settings.SD_DIR, lexiconfoldername, wrongposwordslexiconfilename)
wrongposwordslexicon = initializelexicon(wrongposwordslexiconfullname)

wrongposlemmaslexiconfilename = 'wrongposlemmaslexicon.txt'
wrongposlemmaslexiconfullname = os.path.join(settings.SD_DIR, lexiconfoldername, wrongposlemmaslexiconfilename)
wrongposlemmaslexicon = initializelexicon(wrongposlemmaslexiconfullname)

adj_no_pp_lexicon_filename = 'adj_no_pp_lexicon.txt'
adj_no_pp_lexicon_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, adj_no_pp_lexicon_filename)
adj_no_pp_lexicon = initializelexicon(adj_no_pp_lexicon_fullname)

en_must_do_words_lexicon_filename = 'en_must_do_words_lexicon.txt'
en_must_do_words_lexicon_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, en_must_do_words_lexicon_filename)
en_must_do_words_lexicon = initializelexicon(en_must_do_words_lexicon_fullname)

beroepenfilename = 'beroepen.txt'
beroepenfullname = os.path.join(settings.SD_DIR, lexiconfoldername, beroepenfilename)
# beroepenlist = readcsv(beroepenfullname)
#beroepen = {beroep[0] for _, beroep in beroepenlist}
beroepen = initializelexicon(beroepenfullname)

mass_exceptions_filename = 'mass_exceptions.txt'
mass_exceptions_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, mass_exceptions_filename)
mass_exceptions = initializelexicon(mass_exceptions_fullname)

both_exceptions_filename = 'both_count_mass_exceptions.txt'
both_exceptions_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, both_exceptions_filename)
both_exceptions = initializelexicon(both_exceptions_fullname)

vz_count_n_combinations_filename = 'vz_count_n_combinations.txt'
vz_count_n_combinations_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, vz_count_n_combinations_filename)
vz_count_n_combinations = initializelexicon(vz_count_n_combinations_fullname)

n_v_expressions_filename = 'bare_count_n_v_pairs.txt'
n_v_expressions_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, n_v_expressions_filename)
n_v_expression_list = initializelexicon(n_v_expressions_fullname)

acronyms_filename = "acronyms.txt"
acronyms_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, acronyms_filename)
raw_acronyms_lexicon = initializelexicon(acronyms_fullname)
acronyms_lexicon = {entry[0]:entry[1] for entry in raw_acronyms_lexicon}

valid_asta_words_filename = "valid_asta_words.txt"
valid_asta_words_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, valid_asta_words_filename)
valid_asta_words_lexicon = initializelexicon(valid_asta_words_fullname)

w_pc_exceptions_filename = 'w_pc_exceptions.txt'
w_pc_exceptions_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, w_pc_exceptions_filename)
w_pc_exceptions_set = initializelexicon(w_pc_exceptions_fullname)
w_pc_exceptions_dict = {(w, vz): rel for w, vz, rel in w_pc_exceptions_set}

# validnouns is intended for nouns  that Alpino assigns frame (both,both, both) but that are valid Dutch words
validnouns = {'knijper', 'roosvicee', 'kinderbadje'}

lemmalexiconfilename = 'lemmalexicon.txt'
lemmalexiconfullname = os.path.join(settings.SD_DIR, lexiconfoldername, lemmalexiconfilename)
lemmalexicon = initializelexicondict(lemmalexiconfullname)

cardinallexiconfilename = 'cardinalnumerals.tsv'
cardinallexiconfullname = os.path.join(settings.SD_DIR, lexiconfoldername, cardinallexiconfilename)
cardinallexicon = geninitializelexicondict(cardinallexiconfullname, 0)

known_pronunciation_variants_filename = 'known_pronunciation_variants.txt'
known_pronunciation_variants_fullname = os.path.join(settings.SD_DIR, lexiconfoldername,
                                                     known_pronunciation_variants_filename)
known_pronunciation_variants = get_tuple_lexicon(known_pronunciation_variants_fullname)
known_pronunciation_variants_map = tuple_lexicon_2_map(known_pronunciation_variants)

dat_su_verbs_filename = 'dat_su_verbs.txt'
dat_su_verbs_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, dat_su_verbs_filename)
dat_su_verbs = initializelexicon(dat_su_verbs_fullname)

dat_obj1_verbs_filename = 'dat_obj1_verbs.txt'
dat_obj1_verbs_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, dat_obj1_verbs_filename)
dat_obj1_verbs = initializelexicon(dat_obj1_verbs_fullname)

predicative_pp_expressions_filename = 'predicative_pp_expressions.txt'
predicative_pp_expressions_fullname = os.path.join(settings.SD_DIR, lexiconfoldername, predicative_pp_expressions_filename)
predicative_pp_expressions = initializelexicon(predicative_pp_expressions_fullname)

# put off contains too many wrong words, e.g. so
# lexiconfoldername = 'data/spellingcorrectorlexicon'
# spellingcorrectorlexiconfilename = 'nl.json'
# spellingcorrectorlexiconfullname = os.path.join(settings.SD_DIR, lexiconfoldername, spellingcorrectorlexiconfilename)
# with open(spellingcorrectorlexiconfullname, 'r', encoding='utf8') as spellingcorrectorlexiconfile:
#     raw_spellingcorrectorlexicon = json.load(spellingcorrectorlexiconfile)
#     spellingcorrectorlexicon = {wrd: frq for wrd, frq in raw_spellingcorrectorlexicon.items() if frq > spelling_min_frq}
#     del raw_spellingcorrectorlexicon   # we do not need it anymore


interjections = ['ja', 'nee', 'kijk', 'oh', 'he', 'hoor', 'hè', 'o', 'hee', 'mama', 'okee', 'hé', 'ah', 'oeh', 'au',
                 'oja', 'joh', 'jee', 'mam', 'bah', 'jawel', 'mamma', 'ho', 'boem', 'ha', 'sorry',
                 'ooh', 'daag', 'haha', 'nou', 'papa', 'pappa', 'toe', 'maar', 'oei', 'aah', 'hallo', 'dankjewel',
                 'oeps', 'oo', 'toch', 'wauw', 'goh', 'aha', 'vooruit', 'dan', 'tjonge',
                 'hèhè', 'jaja', 'hoi', 'waar', 'bb', 'help', 'meneer', 'hi', 'ach', 'ee', 'hup', 'oooh', 'heh', 'm',
                 'ma', 'sst', 'och', 'tja', 'lieverd', 'hahaha', 'hoera', 'pap',
                 'echt', 'lalala', 'hopla', 'da', 'pff', 'hai', 'jongens', 'juffrouw', 'jeetje', 'tot', 'ziens', 'hihi',
                 'jonge', 'ohh', 'poeh', 'oef',
                 'meisje', 'aaah', 'auw', 'meid', 'niet', 'poe', 'en', 'schat', 'wel', 'ai', 'goed', 'xxxx',
                 'doei', 'tjongejonge', 'ooooh', 'hoewel', 'of',
                 'oke', 'neenee', 'pfff', 'mens', 'ps', 'oow', 'fff', 'juf', 'mevrouw', 'baby', 'dankuwel', 'waw',
                 'welterusten', 'sehhahahaha', 'hihihi', 'aaaah', 'wee', 'shit',
                 'pa', 'grr', 'weltrusten', 'pats', 'weh', 'stouterd', 'dag', 'joepie', 'neej', 'hoho', 'rara',
                 'joehoe', 'schatje', 'hierzo', 'pffff', 'ahh', 'ahah', 'tjee',
                 'liefje', 'pf', 'ahaha', 'hoppa', 'ahahaha', 'verdorie', 'ssst', 'foei', 'gossie', 'ok', 'joe', 'tsja',
                 'gatverdamme', 'grrr', 'welnee', 'god', 'tjeetje', 'doeg',
                 'wah', 'getver', 'ohja', 'hej', 'zak', 'alhoewel', 'neen', 'goedzo', 'ahahah', 'allee', 'jo', 'jongen',
                 'pardon', 'hihihihi', 'floep', 'lieve', 'gatver', 'kut', 'bro',
                 'mja', 'tsjonge', 'hohoho', 'klopt', 'man', 'jezus', 'truste', 'ppf', 'goedemorgen', 'domoor',
                 'aaaaah', 'okeee', 'yes', 'ahahahaha', 'zo', 'huh']
fillers = ['eh', 'ehm', 'ah', 'boe', 'hm', 'hmm',
           'uh', 'uhm', 'ggg', 'mmm', 'ja', 'nee', 'veh']
allfillers = fillers + ['&-' + filler for filler in fillers] + \
    interjections + ['&-' + intj for intj in interjections]

tsw_non_words = ['ee']

modalverbs = ['hoeven', 'moeten', 'mogen', 'kunnen', 'willen', 'zullen']

preferably_intransitive_verbs = ['gaan', 'slapen', 'rekenen', 'zullen']   #   + modalverbs modalverbs removed

kijkvuadverbs = ['eens', 'dan', 'hier', 'zo']

chatcodes = ["xxx", "xx", "yyy", "yy"]

shortrep_exceptions = ['de', 'we', 'ze', 'me', 'je', 'te']


hebben_zijn_map = {'hebben': 'zijn', 'gehad': 'geweest', 'hebbend': 'zijnd',
                   'heb':'ben', 'hebt': 'bent', 'heeft': 'is',
                   'had': 'was', 'hadden': 'waren'
                   }

disambig_words = {'gebeurd': {"buiging":"zonder", 'frame': 'verb(zijn,psp,intransitive)', 'infl': 'psp',
                              'lcat': 'ppart',"lemma": "gebeuren", "pos": "verb", "positie": "vrij",
                              "postag": "WW(vd,vrij,zonder)", "pt": "ww", "root": "gebeur",
                              'sc': 'intransitive', 'sense': 'gebeur', "word": "gebeurd", "wvorm": "vd" }}



detless_count_nouns = ['papa', 'mama', 'oma', 'opa', 'moeder', 'sinterklaas', 'mam'] + \
                       ['januari', 'februari', 'maart', 'april', 'mei', 'juni', 'juli', 'augustus', 'september',
                        'oktober', 'november', 'december'] + \
                       ['maandag', 'dinsdag', 'woensdag', 'donderdag', 'vrijdag', 'zaterdag', 'zondag'] + \
                       ['morgen', 'overmorgen', 'gisteren'] + \
                       ['kerstmis', 'pasen', 'pinksteren', 'kerst'] +\
                       ['eentje'] + \
                       ['buiten', 'binnen']

predc_detless_count_nouns = ['avond', 'ochtend', 'middag', 'nacht', 'weer']

color_names = ['rood', 'wit', 'blauw', 'oranje', 'zwart', 'geel', 'groen']

chat_xxx_codes = {'xxx', 'yyy', 'www'}

junk = 0

# to have a breakpoint after the last lexicon read



def known_word(word: str, includealpinonouncompound=True) -> bool:
    '''
    a word is considered to be a known_word if it occurs in the word form lexicon,
    if it is a name part, or if it is a chatspecial item, or in a lexicon with additional words,
    or  a compound noun recognised as such by Alpino (the latter unless excluded)
    but not in the nonwordslexicon
    :param word:
    :return:
    '''
    result = informlexicon(word)  or isa_namepart(word) or \
             chatspecial(word) or word in additionalwordslexicon or \
             word in spellingadditions or isallersuperlative(word) or issuperadjective(word)
    if includealpinonouncompound:
        result = result or isalpinonouncompound(word)
    result = result and word not in nonwordslexicon
    return result

def is_acronym(wrd: str) -> bool:
    result = wrd in acronyms_lexicon
    result = result or robust_is_acronym(wrd) or wrd.upper() in acronyms_lexicon
    return result

def robust_is_acronym(wrd:str) -> bool:
    result = wrd.lower() not in chat_xxx_codes and len(wrd) >= 1 and wrd[0].isupper() and wrd[-1].isupper()
    return result

def validword(wrd: str, methodname: MethodName, includealpinonouncompound=True) -> bool:
    result = wrd == '' or known_word(wrd, includealpinonouncompound=includealpinonouncompound)
    if methodname in {tarsp, stap}:
        result = result and not nochildword(wrd)
    return result

def validnotalpinocompoundword(wrd: str, methodname: MethodName) -> bool:
    result = validword(wrd, methodname, includealpinonouncompound=False)
    return result
